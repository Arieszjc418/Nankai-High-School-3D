import Ajv2020 from 'ajv/dist/2020.js';
import schema from '../manifest.schema.json' with { type: 'json' };

export const ajv = new Ajv2020({ code: { source: true } });
export const validate = ajv.compile(schema);

// Read only the standard JSON chunk to discover public media, never geometry or accessors.
export function publicManifest(bytes) {
  if (bytes.toString('ascii', 0, 4) !== 'glTF' || bytes.readUInt32LE(4) !== 2 ||
      bytes.readUInt32LE(8) !== bytes.length || bytes.toString('ascii', 16, 20) !== 'JSON') {
    throw new Error('Expected a glTF 2.0 binary');
  }
  const metadata = JSON.parse(bytes.toString('utf8', 20, 20 + bytes.readUInt32LE(12)));
  for (const entries of [metadata.buffers, metadata.images]) {
    if (entries?.some(item => item.uri && !item.uri.startsWith('data:'))) {
      throw new Error('External glTF resources are not allowed');
    }
  }
  const roots = metadata.nodes.filter(node => node.name === 'CampusRoot');
  if (roots.length !== 1) throw new Error('Expected one CampusRoot');
  const manifest = JSON.parse(roots[0].extras.campus_manifest);
  if (!validate(manifest)) throw new Error(ajv.errorsText(validate.errors));
  return manifest;
}
