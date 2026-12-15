import { readFile } from 'node:fs/promises';
import { Navigation } from '../src/navigation.ts';

export function validateRoutes(manifest) {
  const navigation = new Navigation(manifest);
  try {
    return Object.fromEntries(manifest.routes.map(route => [route.id, navigation.testRoute(route)]));
  } finally {
    navigation.dispose();
  }
}

if (import.meta.main) {
  if (process.argv.length !== 3) throw new Error('Usage: node tools/routes.mjs <manifest.json>');
  const manifest = JSON.parse(await readFile(process.argv[2], 'utf8'));
  console.log(JSON.stringify(validateRoutes(manifest)));
}
