import { readdirSync } from "node:fs";
import { join } from "node:path";

/** One record in Vite's build manifest. `imports` and `dynamicImports` are manifest keys. */
export interface ManifestChunk {
  file: string;
  src?: string;
  isEntry?: boolean;
  isDynamicEntry?: boolean;
  imports?: string[];
  dynamicImports?: string[];
  css?: string[];
  assets?: string[];
}

export type Manifest = Record<string, ManifestChunk>;

export interface BundleGroup {
  key: string;
  files: string[];
}

export interface BundleGroups {
  initial: BundleGroup;
  lazy: BundleGroup[];
}

const COUNTED = /\.(?:css|js|mjs)$/;

export const INITIAL_RAW_BUDGET_BYTES = 120_000;
export const INITIAL_GZIP_BUDGET_BYTES = 45_000;
export const LAZY_RAW_BUDGET_BYTES = 40_000;
export const LAZY_GZIP_BUDGET_BYTES = 14_000;
export const TOTAL_RAW_BUDGET_BYTES = 150_000;
export const TOTAL_GZIP_BUDGET_BYTES = 55_000;

export function isOverBudget(total: { raw: number; gzip: number }, rawBudget: number, gzipBudget: number): boolean {
  return total.raw > rawBudget || total.gzip > gzipBudget;
}

/** JS and CSS under `build/assets`, including files the manifest graph does not name. Paths are relative to `build/`. */
export function listCountedAssets(assetsDir: string): string[] {
  const files: string[] = [];
  function walk(dir: string, prefix: string): void {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const rel = `${prefix}/${entry.name}`;
      if (entry.isDirectory()) walk(join(dir, entry.name), rel);
      else if (COUNTED.test(entry.name)) files.push(rel);
    }
  }
  walk(assetsDir, "assets");
  files.sort();
  return files;
}

function countedFiles(chunk: ManifestChunk): string[] {
  const files = [chunk.file, ...(chunk.css ?? [])];
  return files.filter((file) => COUNTED.test(file));
}

function walkStatic(manifest: Manifest, key: string, seen: Set<string>, files: string[]): void {
  if (seen.has(key)) return;
  const chunk = manifest[key];
  if (!chunk) throw new Error(`Manifest is missing "${key}".`);
  seen.add(key);
  for (const file of countedFiles(chunk)) {
    if (!files.includes(file)) files.push(file);
  }
  for (const imported of chunk.imports ?? []) walkStatic(manifest, imported, seen, files);
}

function lazyRoots(manifest: Manifest, entryKeys: string[], initialKeys: Set<string>): string[] {
  const roots: string[] = [];
  const seenRoots = new Set<string>();
  const visited = new Set<string>();

  function visit(key: string): void {
    if (visited.has(key)) return;
    const chunk = manifest[key];
    if (!chunk) throw new Error(`Manifest is missing "${key}".`);
    visited.add(key);
    for (const dynamic of chunk.dynamicImports ?? []) {
      if (initialKeys.has(dynamic) || seenRoots.has(dynamic)) continue;
      seenRoots.add(dynamic);
      roots.push(dynamic);
    }
    for (const imported of chunk.imports ?? []) visit(imported);
    for (const dynamic of chunk.dynamicImports ?? []) visit(dynamic);
  }

  for (const key of entryKeys) visit(key);
  return roots;
}

/** Initial load is every `isEntry` chunk plus its static imports. Each dynamic import is its own lazy group. */
export function groupsFromManifest(manifest: Manifest): BundleGroups {
  const entryKeys = Object.keys(manifest).filter((key) => manifest[key]?.isEntry);
  if (entryKeys.length === 0) throw new Error("Manifest has no entry.");

  const initialKeys = new Set<string>();
  const initialFiles: string[] = [];
  for (const key of entryKeys) walkStatic(manifest, key, initialKeys, initialFiles);

  const lazy = lazyRoots(manifest, entryKeys, initialKeys).map((key) => {
    const files: string[] = [];
    walkStatic(manifest, key, new Set(initialKeys), files);
    return { key, files };
  });

  return { initial: { key: entryKeys.join(", "), files: initialFiles }, lazy };
}
