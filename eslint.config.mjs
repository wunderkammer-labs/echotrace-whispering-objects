import js from '@eslint/js';
import globals from 'globals';

export default [
  { ignores: ['tests/visual/reference/**'] },
  js.configs.recommended,
  {
    files: ['*.mjs', 'scripts/**/*.mjs', 'tests/e2e/**/*.mjs'],
    languageOptions: { globals: { ...globals.node, ...globals.browser } },
  },
  {
    files: ['hub/dashboard/static/**/*.js', 'scripts/component_demos/**/*.js'],
    languageOptions: { globals: globals.browser },
  },
];
