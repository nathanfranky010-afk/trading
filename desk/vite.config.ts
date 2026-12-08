import { readFileSync } from "node:fs";
import { sep } from "node:path";

import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";

const KIT_COPY = "?kit-copy";

// Modules the desk and the kit both touch. A second copy lets Rollup keep the
// kit-only exports out of the desk entry. The reactive runtime stays shared:
// mount() on the desk chunk and the kit component have to use one effect stack.
const KIT_COPY_SUFFIXES = [
  "/internal/client/index.js",
  "/internal/init-operations.js",
  "/internal/client/dom/operations.js",
  "/internal/client/dom/css.js",
  "/internal/client/dom/elements/attributes.js",
  "/internal/client/dom/elements/style.js",
  "/internal/client/dom/elements/attachments.js",
  "/internal/client/dom/elements/misc.js",
  "/internal/client/reactivity/props.js",
  "/internal/shared/attributes.js",
  "/svelte/src/utils.js",
];

function fromKit(importer) {
  if (!importer) return false;
  if (importer.includes(KIT_COPY)) return true;
  const file = importer.split("?")[0];
  return file.includes(`${sep}src${sep}ui${sep}`);
}

function copyTarget(id) {
  const file = id.split("?")[0];
  if (!file.includes(`${sep}node_modules${sep}svelte${sep}`)) return false;
  return KIT_COPY_SUFFIXES.some((suffix) => file.endsWith(suffix));
}

// Vite wraps every literal import() in __vitePreload. The kit chunk has no CSS
// to preload (styles are injected), so the helper would sit on the desk entry
// and only call import().
const PRELOAD_CALL =
  /__vitePreload\(\s*\(\)\s*=>\s*(import\([^)]+\))\s*,\s*__VITE_IS_MODERN__\s*\?\s*__VITE_PRELOAD__\s*:\s*void 0\s*\)/g;

function stripPreloadHelper(code) {
  const start = code.indexOf("const scriptRel");
  const marker = code.indexOf("vite:preloadError");
  if (start < 0 || marker < 0 || marker < start) return code;
  const fn = code.indexOf("function preload", start);
  const open = code.indexOf("{", fn);
  let depth = 0;
  let end = open;
  for (; end < code.length; end++) {
    if (code[end] === "{") depth++;
    else if (code[end] === "}") {
      depth--;
      if (depth === 0) {
        end++;
        break;
      }
    }
  }
  if (code[end] === ";") end++;
  return code.slice(0, start) + code.slice(end);
}

export default defineConfig({
  base: "/desk/",
  plugins: [
    svelte({
      compilerOptions: {
        // Kit styles travel inside the lazy chunk. A split stylesheet is pulled
        // back into the desk entry by Vite's preload list.
        css: ({ filename }) => (filename.includes(`${sep}src${sep}ui${sep}`) ? "injected" : "external"),
      },
    }),
    {
      name: "kit-svelte-copy",
      enforce: "pre",
      async resolveId(source, importer, options) {
        if (source.endsWith(KIT_COPY)) return source;
        if (!fromKit(importer)) return null;
        const resolved = await this.resolve(source, importer.split("?")[0], { ...options, skipSelf: true });
        if (!resolved || resolved.external) return null;
        const id = resolved.id.split("?")[0];
        if (!copyTarget(id)) return null;
        return id + KIT_COPY;
      },
      load(id) {
        if (!id.endsWith(KIT_COPY)) return null;
        return readFileSync(id.slice(0, -KIT_COPY.length), "utf8");
      },
    },
    {
      name: "drop-kit-preload-helper",
      renderChunk(code) {
        if (!code.includes("__vitePreload")) return null;
        const rewritten = code.replace(PRELOAD_CALL, "$1");
        if (rewritten === code) {
          const at = code.indexOf("__vitePreload");
          this.error(`preload rewrite missed: ${code.slice(at, at + 240)}`);
        }
        const stripped = stripPreloadHelper(rewritten);
        if (stripped.includes("__vitePreload") || stripped.includes("vite:preloadError")) {
          this.error("preload helper is still in the desk chunk");
        }
        return { code: stripped, map: null };
      },
    },
  ],
  build: {
    outDir: "build",
    emptyOutDir: true,
    // The kit route is a separate chunk. Its stylesheet stays out of the desk entry.
    cssCodeSplit: true,
    modulePreload: false,
    // check-bundle.ts walks this file. Hashed chunk names are not a stable list.
    manifest: true,
    assetsInlineLimit: 0,
  },
});
