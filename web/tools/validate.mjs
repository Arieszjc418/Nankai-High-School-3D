import { readFile } from 'node:fs/promises';
import { basename } from 'node:path';
import validator from 'gltf-validator';

try {
  const input = process.argv[2];
  if (!input || process.argv.length !== 3) throw new Error('Usage: node tools/validate.mjs <path.glb>');
  const report = await validator.validateBytes(await readFile(input), {
    uri: basename(input), format: 'glb', maxIssues: 0, writeTimestamp: false,
  });
  console.log(JSON.stringify(report));
  if (report.issues.numErrors) process.exitCode = 1;
} catch (error) {
  console.log(JSON.stringify({ error: error.message }));
  process.exitCode = 2;
}
