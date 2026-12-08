import { existsSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

import {
  groupsFromManifest,
  INITIAL_GZIP_BUDGET_BYTES,
  INITIAL_RAW_BUDGET_BYTES,
  isOverBudget,
  LAZY_GZIP_BUDGET_BYTES,
  LAZY_RAW_BUDGET_BYTES,
  listCountedAssets,
  TOTAL_GZIP_BUDGET_BYTES,
  TOTAL_RAW_BUDGET_BYTES,
  type Manifest,
} from "./bundle-graph.ts";

// Initial load: the desk entry, its CSS, and static imports.
// Each lazy chunk has its own budget. The total is every JS and CSS file in build/assets.
// The Vite manifest is read from .bundle/manifest.json (outside the served build) when
// the build has already moved it, otherwise from build/.vite/manifest.json, which is then removed.
// 2026-12-08, Node zlib.gzipSync, after the screen split: initial 88,859 raw / 33,033 gzip. Total 120,072 raw / 43,669 gzip.
const outDir = "build";
const servedManifest = join(outDir, ".vite", "manifest.json");
const storedManifest = join(".bundle", "manifest.json");

interface Measured {
  path: string;
  raw: number;
  gzip: number;
}

function measure(relativePath: string): Measured {
  const path = join(outDir, relativePath);
  const bytes = readFileSync(path);
  return { path, raw: bytes.length, gzip: gzipSync(bytes).length };
}

function sum(rows: Measured[]): { raw: number; gzip: number } {
  return rows.reduce((total, row) => ({ raw: total.raw + row.raw, gzip: total.gzip + row.gzip }), { raw: 0, gzip: 0 });
}

function printGroup(
  label: string,
  rows: Measured[],
  budget: { raw: number; gzip: number },
): { raw: number; gzip: number } {
  const width = Math.max(label.length, ...rows.map((row) => row.path.length));
  console.log(label);
  for (const row of rows) {
    console.log(
      `  ${row.path.padEnd(width)}  raw ${String(row.raw).padStart(7)}  gzip ${String(row.gzip).padStart(6)}`,
    );
  }
  const total = sum(rows);
  console.log(
    `  ${label.padEnd(width)}  raw ${String(total.raw).padStart(7)}  gzip ${String(total.gzip).padStart(6)}  budget ${budget.raw} raw / ${budget.gzip} gzip`,
  );
  return total;
}

const manifestPath = existsSync(servedManifest) ? servedManifest : storedManifest;
if (!existsSync(manifestPath)) {
  console.error("Vite manifest is missing. Run npm run build first.");
  process.exit(1);
}

const manifest = JSON.parse(readFileSync(manifestPath, "utf8")) as Manifest;
const groups = groupsFromManifest(manifest);
const failures: string[] = [];

const initialRows = groups.initial.files.map(measure);
const initial = printGroup("initial load", initialRows, {
  raw: INITIAL_RAW_BUDGET_BYTES,
  gzip: INITIAL_GZIP_BUDGET_BYTES,
});
if (isOverBudget(initial, INITIAL_RAW_BUDGET_BYTES, INITIAL_GZIP_BUDGET_BYTES)) {
  failures.push("Initial load is over the budget in desk/scripts/check-bundle.ts.");
}

for (const group of groups.lazy) {
  const rows = group.files.map(measure);
  const total = printGroup(`lazy ${group.key}`, rows, { raw: LAZY_RAW_BUDGET_BYTES, gzip: LAZY_GZIP_BUDGET_BYTES });
  if (isOverBudget(total, LAZY_RAW_BUDGET_BYTES, LAZY_GZIP_BUDGET_BYTES)) {
    failures.push(`Lazy chunk ${group.key} is over the budget in desk/scripts/check-bundle.ts.`);
  }
}

const assetsDir = join(outDir, "assets");
if (!existsSync(assetsDir)) {
  console.error("build/assets is missing. Run npm run build first.");
  process.exit(1);
}
const allRows = listCountedAssets(assetsDir).map(measure);
const total = printGroup("total", allRows, { raw: TOTAL_RAW_BUDGET_BYTES, gzip: TOTAL_GZIP_BUDGET_BYTES });
if (isOverBudget(total, TOTAL_RAW_BUDGET_BYTES, TOTAL_GZIP_BUDGET_BYTES)) {
  failures.push("Total JS and CSS in build/assets is over the budget in desk/scripts/check-bundle.ts.");
}

rmSync(join(outDir, ".vite"), { recursive: true, force: true });
if (existsSync(servedManifest)) {
  failures.push("Vite manifest is still in the served build.");
}

if (failures.length > 0) {
  for (const failure of failures) console.error(failure);
  process.exit(1);
}
