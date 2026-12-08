import { existsSync, mkdirSync, renameSync, rmSync } from "node:fs";
import { dirname, isAbsolute, join } from "node:path";

import type { Plugin, ResolvedConfig } from "vite";

const PRELOAD_HELPER_ID = "\0vite/preload-helper.js";

/**
 * Vite wraps every literal import() in __vitePreload. The full helper is about
 * 1.3KB on the desk entry and, with modulePreload off and kit CSS injected, only
 * calls the loader. Replacing the virtual module keeps that call working when
 * Rollup inlines a module that is both statically and dynamically imported.
 */
export function thinPreloadHelper(): Plugin {
  return {
    name: "thin-preload-helper",
    apply: "build",
    enforce: "pre",
    load(id) {
      if (id !== PRELOAD_HELPER_ID) return null;
      return "export const __vitePreload = (baseModule) => baseModule();\n";
    },
  };
}

/** Vite writes the manifest under outDir. Move it out of the served build. */
export function relocateBuildManifest(): Plugin {
  let served = "";
  let stored = "";
  return {
    name: "relocate-build-manifest",
    apply: "build",
    configResolved(config: ResolvedConfig) {
      const outDir = isAbsolute(config.build.outDir) ? config.build.outDir : join(config.root, config.build.outDir);
      served = join(outDir, ".vite", "manifest.json");
      stored = join(config.root, ".bundle", "manifest.json");
    },
    closeBundle() {
      if (!existsSync(served)) return;
      mkdirSync(dirname(stored), { recursive: true });
      renameSync(served, stored);
      rmSync(dirname(served), { recursive: true, force: true });
    },
  };
}
