import { build } from 'esbuild';
import standalone from 'ajv/dist/standalone/index.js';
import { parseArgs } from 'node:util';
import { open, readFile, rename, rm, lstat } from 'node:fs/promises';
import { resolve, dirname, basename } from 'node:path';
import { ajv, validate, publicManifest } from './manifest.mjs';
import './schema.mjs';

const { values } = parseArgs({ options: {
  input: { type: 'string' }, out: { type: 'string' }, external: { type: 'boolean' },
} });
if (!values.input || !values.out) throw new Error('Usage: node tools/build.mjs --input path.glb --out path.html [--external]');
const base = process.env.INIT_CWD ?? process.cwd();
const input = resolve(base, values.input);
const out = resolve(base, values.out);
if (!/\.html$/i.test(out) || !/\.glb$/i.test(input)) throw new Error('Expected .glb input and .html output');
if (values.external && dirname(out) !== dirname(input)) throw new Error('Serve the development page beside its model');
const web = resolve(import.meta.dirname, '..');
// Rebuild subsets at the project root. CJK sources: github.com/notofonts/noto-cjk,
// Serif2.003:Serif/OTC/NotoSerifCJK-SemiBold.ttc and Sans2.004:Sans/OTC/NotoSansCJK-Medium.ttc.
// Point OTC at the directory containing those two collections (face 2 is Simplified Chinese).
//   subset() { uv run --locked --with fonttools==4.69.1 --with brotli==1.2.1 pyftsubset "$@" --flavor=woff2 --name-IDs=0,1,2,3,4,5,6,13,14; }
//   subset assets/fonts/MaShanZheng-Regular.ttf --text=天津南开中学 --output-file=assets/fonts/AtlasWordmark.woff2
//   titles() { cat studio/{cameras,inventory,plate-key,routes}.json src/campus_studio/plates.py; }
//   { titles; cat web/src/index.html web/src/{ui,catalogue,collection,landmarks}.ts; } | subset "$OTC/NotoSerifCJK-SemiBold.ttc" --font-number=2 --text-file=/dev/stdin --unicodes=20-7E --output-file=assets/fonts/AtlasSerif.woff2
//   { titles; cat studio/project.json src/campus_studio/presentation.py web/src/index.html web/src/*.ts; } | subset "$OTC/NotoSansCJK-Medium.ttc" --font-number=2 --text-file=/dev/stdin --unicodes=20-7E --output-file=assets/fonts/AtlasSans.woff2
const fonts = resolve(web, '../assets/fonts');
const faces = [['Serif', 600], ['Sans', 500]];
const [glb, template, css, inscription, script, threeLicense, ajvLicense, fontLicense, fontStyles] = await Promise.all([
  readFile(input), readFile(resolve(web, 'src/index.html'), 'utf8'), readFile(resolve(web, 'src/style.css'), 'utf8'),
  readFile(resolve(web, 'src/inscription.svg'), 'utf8'),
  build({
    absWorkingDir: web, entryPoints: ['src/main.ts'], format: 'iife', platform: 'browser', bundle: true,
    minify: true, legalComments: 'inline', target: 'es2022', write: false, charset: 'utf8',
    plugins: [{ name: 'campus-schema', setup(builder) {
      builder.onResolve({ filter: /^campus:manifest$/ }, () => ({ namespace: 'generated', path: 'validator.cjs' }));
      builder.onLoad({ filter: /.*/, namespace: 'generated' }, () => ({
        contents: standalone(ajv, validate), loader: 'js', resolveDir: web,
      }));
    } }],
  }),
  readFile(resolve(web, 'node_modules/three/LICENSE'), 'utf8'), readFile(resolve(web, 'node_modules/ajv/LICENSE'), 'utf8'),
  Promise.all(['Atlas-OFL.txt', 'MaShanZheng-OFL.txt'].map(file => readFile(resolve(fonts, file), 'utf8'))),
  Promise.all(faces.map(async ([face, weight]) => {
    const data = await readFile(resolve(fonts, `Atlas${face}.woff2`), 'base64');
    return `@font-face{font-family:"Atlas ${face}";font-weight:${weight};font-display:swap;src:url(data:font/woff2;base64,${data}) format("woff2")}`;
  })),
]);
const manifest = publicManifest(glb);
const stage = `${out}.${process.pid}.tmp`;
const html = await open(stage, 'wx');
try {
  await html.writeFile(template.replace('<!-- inscription -->', () => inscription)
    .replace('<!-- styles -->', () => `<style>${fontStyles.join('\n')}\n${css}</style>`));
  if (values.external) {
    await html.writeFile(`<meta id="campus-source" content="${encodeURIComponent(basename(input))}">`);
  } else {
    await html.writeFile('<script id="campus-glb" type="application/octet-stream">');
    await html.writeFile(glb.toString('base64'));
    await html.writeFile('</script>\n');
  }
  // Only explicitly released media in the public manifest, never a directory glob or an external URL.
  const ids = new Set();
  for (const media of manifest.media) {
    if (ids.has(media.id) || !/^[\w.-]+\.(?:png|jpe?g)$/i.test(media.file)) throw new Error(`Invalid media ${media.id}`);
    ids.add(media.id);
    if (media.kind === 'reference' && (!media.attribution.trim() || !/^https?:\/\//.test(media.url ?? ''))) {
      throw new Error(`Missing attribution or source for ${media.id}`);
    }
    const file = resolve(dirname(input), media.file);
    if (!(await lstat(file)).isFile()) throw new Error(`Not a regular file: ${media.file}`);
    if (values.external) continue;
    const type = /\.png$/i.test(media.file) ? 'image/png' : 'image/jpeg';
    await html.writeFile(`<script id="media-${media.id}" type="${type}">`);
    await html.writeFile(await readFile(file, 'base64'));
    await html.writeFile('</script>\n');
  }
  // Browsable while the much larger 3D scene is in flight. Only released
  // render metadata goes here; the actual bytes stay in their single block.
  const prints = JSON.stringify(manifest.media.filter(item => item.kind === 'render')).replaceAll('<', '\\u003c');
  await html.writeFile(`<script type="application/json" id="prints-data">${prints}</script>\n`);
  await html.writeFile(`<script>/*! three.js\n${threeLicense}\nAjv\n${ajvLicense}\n${fontLicense.join('\n')} */\n${script.outputFiles[0].text}</script>\n</body></html>\n`);
  await html.close();
  await rename(stage, out);
} finally {
  await html.close();
  await rm(stage, { force: true });
}
