import js from "@eslint/js";
import prettier from "eslint-config-prettier";
import svelte from "eslint-plugin-svelte";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  {
    ignores: ["build/**", "node_modules/**"],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...svelte.configs.recommended,
  ...svelte.configs.prettier,
  {
    languageOptions: {
      globals: { ...globals.browser, ...globals.node },
    },
    rules: {
      // App.svelte calls URLSearchParams set/delete for the query string.
      // SvelteURLSearchParams would change how those updates propagate.
      "svelte/prefer-svelte-reactivity": "off",
      // An {#each} key changes which DOM nodes Svelte reuses. These lists are
      // replaced together and have no per-row state, so the templates stay as they are.
      "svelte/require-each-key": "off",
    },
  },
  {
    files: ["**/*.svelte"],
    languageOptions: {
      parserOptions: {
        parser: tseslint.parser,
        extraFileExtensions: [".svelte"],
      },
    },
  },
  prettier,
);
