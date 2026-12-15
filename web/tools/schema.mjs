import { readFile, writeFile } from 'node:fs/promises';
import { compile } from 'json-schema-to-typescript';
import schema from '../manifest.schema.json' with { type: 'json' };

// The generator consumes draft-7 tuples; runtime validation uses the original 2020-12 schema.
function forGenerator(value) {
  if (Array.isArray(value)) return value.map(forGenerator);
  if (typeof value !== 'object' || value === null) return value;
  const result = {};
  for (const [key, child] of Object.entries(value)) {
    if (key === 'title' && typeof child === 'string' && value.type !== 'object') continue;
    result[key === 'prefixItems' ? 'items' : key] = forGenerator(child);
  }
  return result;
}

const output = new URL('../src/schema.d.ts', import.meta.url);
const types = await compile(forGenerator(schema), schema.title, {
  bannerComment: '// Generated from manifest.schema.json by node tools/schema.mjs.',
  style: { singleQuote: true },
});
const previous = await readFile(output, 'utf8').catch(error => {
  if (error.code !== 'ENOENT') throw error;
});
if (types !== previous) await writeFile(output, types);
