import { label } from "./shared.js";

// shared.js is imported both ways. Rollup inlines that dynamic import into this chunk.

globalThis.__deskMixed = {
  async loadShared() {
    const mod = await import("./shared.js");
    return label + mod.label;
  },
  loadLazy() {
    return import("./lazy.js");
  },
};
