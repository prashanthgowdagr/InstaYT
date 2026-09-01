// ESLint configuration — AAH scaffold default (flat config).
//
// Deliberately imports nothing: eslint's own recommended config would need
// `@eslint/js`, and a missing import makes eslint fail to load rather than
// report findings — which the standards gate must treat as "could not check".
// Extend this file (do not replace it) when the package needs real plugins;
// add the plugin to devDependencies in the same change.
//
// Extended by MOD-001: added @typescript-eslint/parser for TS/TSX files so
// that TypeScript-specific syntax (type aliases, as const, return types) is
// parsed correctly — the default parser cannot handle these constructs.
// @typescript-eslint/parser added to devDependencies in the same change.

import tsParser from "@typescript-eslint/parser";
import tsPlugin from "@typescript-eslint/eslint-plugin";

export default [
  {
    ignores: [
      ".aah/**",
      ".claude/**",
      "node_modules/**",
      "dist/**",
      "build/**",
      "coverage/**",
    ],
  },
  {
    // Plain JS/JSX files — default parser is fine.
    files: ["**/*.{js,mjs,cjs,jsx}"],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
    },
    rules: {
      "no-unused-vars": "warn",
      "no-undef": "off",
    },
  },
  {
    // TypeScript / TSX files — use the TS parser so type syntax is understood.
    // The @typescript-eslint/no-unused-vars rule replaces no-unused-vars to avoid
    // false positives on type-only parameter names in function type annotations.
    files: ["**/*.{ts,tsx}"],
    plugins: {
      "@typescript-eslint": tsPlugin,
    },
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      parser: tsParser,
    },
    rules: {
      "no-unused-vars": "off",
      "@typescript-eslint/no-unused-vars": "warn",
      "no-undef": "off",
    },
  },
];
