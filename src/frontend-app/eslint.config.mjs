import js from '@eslint/js';
import globals from 'globals';

export default [
  {ignores:['node_modules/**','test-results/**','playwright-report/**']},
  js.configs.recommended,
  {files:['src/**/*.js','src/**/*.mjs'],languageOptions:{globals:globals.browser}},
  {files:['*.mjs','tests/**/*.mjs'],languageOptions:{globals:{...globals.node,...globals.browser}}},
];
