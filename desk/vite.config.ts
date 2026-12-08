import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";

export default defineConfig({
  base: "/desk/",
  plugins: [svelte()],
  build: {
    outDir: "build",
    emptyOutDir: true,
    // The kit route is a separate chunk. Its stylesheet stays out of the desk entry.
    cssCodeSplit: true,
    assetsInlineLimit: 0,
  },
});
