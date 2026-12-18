import cloudflare from '@cloudflare/oxlint-config';
import { defineConfig } from 'oxlint';

export default defineConfig({
  extends: [cloudflare],
  env: cloudflare.env,
  ignorePatterns: [...cloudflare.ignorePatterns, 'dist/circuit-data.mjs'],
  rules: {
    'curly': 'off',
    'no-promise-executor-return': 'off',
    'no-unused-vars': 'off',
    'prefer-const': 'off',
    'unicorn/catch-error-name': 'off',
    'unicorn/numeric-separators-style': 'off',
    'unicorn/prefer-number-properties': 'off',
    'unicorn/prefer-structured-clone': 'off',
  },
});
