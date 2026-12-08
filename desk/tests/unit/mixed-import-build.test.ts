import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { cp, mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import test from "node:test";

import { build } from "vite";

import { relocateBuildManifest, thinPreloadHelper } from "../../scripts/preload-helper.ts";

interface MixedChunk {
  file: string;
  isEntry?: boolean;
}

interface DeskMixed {
  loadShared: () => Promise<string>;
  loadLazy: () => Promise<{ label: string }>;
}

const holder = globalThis as typeof globalThis & { __deskMixed?: DeskMixed };
const here = dirname(fileURLToPath(import.meta.url));

test("the desk build uses the thin preload helper", () => {
  const source = readFileSync(new URL("../../vite.config.ts", import.meta.url), "utf8");
  assert.match(source, /thinPreloadHelper\(/);
  assert.match(source, /relocateBuildManifest\(/);
  assert.doesNotMatch(source, /drop-kit-preload-helper/);
});

test("a module that is both statically and dynamically imported builds", async () => {
  const fixture = join(here, "../fixtures/mixed-import");
  const root = await mkdtemp(join(tmpdir(), "desk-mixed-"));
  try {
    await cp(fixture, root, { recursive: true });
    await build({
      root,
      configFile: false,
      logLevel: "silent",
      plugins: [thinPreloadHelper(), relocateBuildManifest()],
      build: {
        outDir: "dist",
        emptyOutDir: true,
        modulePreload: false,
        manifest: true,
      },
    });

    const manifestPath = join(root, ".bundle", "manifest.json");
    const manifest = JSON.parse(readFileSync(manifestPath, "utf8")) as Record<string, MixedChunk>;
    const entry = Object.values(manifest).find((chunk) => chunk.isEntry);
    assert.ok(entry);
    assert.equal(existsSync(join(root, "dist", ".vite")), false);

    const js = readFileSync(join(root, "dist", entry.file), "utf8");
    assert.equal(js.includes("vite:preloadError"), false);
    assert.match(js, /Promise\.resolve\(\)/);

    await import(pathToFileURL(join(root, "dist", entry.file)).href);
    assert.equal(await holder.__deskMixed?.loadShared(), "sharedshared");
    assert.equal((await holder.__deskMixed?.loadLazy())?.label, "lazy");
  } finally {
    delete holder.__deskMixed;
    await rm(root, { recursive: true, force: true });
  }
});
