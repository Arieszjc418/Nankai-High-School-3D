declare module 'campus:manifest' {
  const validate: import('ajv').ValidateFunction<import('./schema.d.ts').CampusManifest>;
  export default validate;
}
