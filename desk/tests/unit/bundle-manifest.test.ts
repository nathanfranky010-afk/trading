import assert from "node:assert/strict";
import test from "node:test";

import { groupsFromManifest, type Manifest } from "../../scripts/bundle-graph.ts";

const manifest: Manifest = {
  "index.html": {
    file: "assets/index-abc.js",
    isEntry: true,
    imports: ["_shared-def.js"],
    dynamicImports: ["src/ui/Kit.svelte"],
    css: ["assets/index-abc.css"],
    assets: ["assets/logo.png"],
  },
  "_shared-def.js": {
    file: "assets/shared-def.js",
    imports: ["index.html"],
  },
  "src/ui/Kit.svelte": {
    file: "assets/Kit-ghi.js",
    isDynamicEntry: true,
    imports: ["index.html", "_kit-only.js"],
    dynamicImports: ["src/ui/extra.svelte"],
    css: ["assets/Kit-ghi.css"],
  },
  "_kit-only.js": {
    file: "assets/kit-only.js",
  },
  "src/ui/extra.svelte": {
    file: "assets/extra-jkl.js",
    isDynamicEntry: true,
    imports: ["src/ui/Kit.svelte"],
  },
};

test("the initial load is the entry, its CSS, and static imports", () => {
  const groups = groupsFromManifest(manifest);
  assert.deepEqual(groups.initial.files, ["assets/index-abc.js", "assets/index-abc.css", "assets/shared-def.js"]);
});

test("a lazy chunk keeps its own files and leaves the initial load out", () => {
  const groups = groupsFromManifest(manifest);
  const kit = groups.lazy.find((group) => group.key === "src/ui/Kit.svelte");
  assert.ok(kit);
  assert.deepEqual(kit.files, ["assets/Kit-ghi.js", "assets/Kit-ghi.css", "assets/kit-only.js"]);
});

test("a nested dynamic import is a separate lazy chunk", () => {
  const groups = groupsFromManifest(manifest);
  const extra = groups.lazy.find((group) => group.key === "src/ui/extra.svelte");
  assert.ok(extra);
  assert.deepEqual(extra.files, [
    "assets/extra-jkl.js",
    "assets/Kit-ghi.js",
    "assets/Kit-ghi.css",
    "assets/kit-only.js",
  ]);
});

test("a manifest that names a missing import fails", () => {
  const broken: Manifest = { "index.html": { file: "assets/index.js", isEntry: true, imports: ["missing.js"] } };
  assert.throws(() => groupsFromManifest(broken), /missing.js/);
});
