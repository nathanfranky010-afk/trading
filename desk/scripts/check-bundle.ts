import { readFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

import { groupsFromManifest, type Manifest } from "./bundle-graph.ts";

// Initial load only: the desk entry, its CSS, and static imports from build/.vite/manifest.json.
// 2026-12-08, Node zlib.gzipSync: 87,004 raw bytes and 32,516 gzip bytes.
// 120,000 / 45,000 cover that initial load. Each lazy chunk is 40,000 raw / 14,000 gzip.
const INITIAL_RAW_BUDGET_BYTES = 120_000;
const INITIAL_GZIP_BUDGET_BYTES = 45_000;
const LAZY_RAW_BUDGET_BYTES = 40_000;
const LAZY_GZIP_BUDGET_BYTES = 14_000;

const outDir = "build";
const manifestPath = join(outDir, ".vite", "manifest.json");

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
  budget: { raw: number; gzip: number } | null,
): { raw: number; gzip: number } {
  const width = Math.max(label.length, ...rows.map((row) => row.path.length));
  console.log(label);
  for (const row of rows) {
    console.log(
      `  ${row.path.padEnd(width)}  raw ${String(row.raw).padStart(7)}  gzip ${String(row.gzip).padStart(6)}`,
    );
  }
  const total = sum(rows);
  const budgetText = budget ? `  budget ${budget.raw} raw / ${budget.gzip} gzip` : "";
  console.log(
    `  ${label.padEnd(width)}  raw ${String(total.raw).padStart(7)}  gzip ${String(total.gzip).padStart(6)}${budgetText}`,
  );
  return total;
}

function over(total: { raw: number; gzip: number }, rawBudget: number, gzipBudget: number): boolean {
  return total.raw > rawBudget || total.gzip > gzipBudget;
}

const manifest = JSON.parse(readFileSync(manifestPath, "utf8")) as Manifest;
const groups = groupsFromManifest(manifest);
const failures: string[] = [];

const initialRows = groups.initial.files.map(measure);
const initial = printGroup("initial load", initialRows, {
  raw: INITIAL_RAW_BUDGET_BYTES,
  gzip: INITIAL_GZIP_BUDGET_BYTES,
});
if (over(initial, INITIAL_RAW_BUDGET_BYTES, INITIAL_GZIP_BUDGET_BYTES)) {
  failures.push("Initial load is over the budget in desk/scripts/check-bundle.ts.");
}

const counted = new Set(groups.initial.files);
for (const group of groups.lazy) {
  const rows = group.files.map(measure);
  const total = printGroup(`lazy ${group.key}`, rows, { raw: LAZY_RAW_BUDGET_BYTES, gzip: LAZY_GZIP_BUDGET_BYTES });
  for (const file of group.files) counted.add(file);
  if (over(total, LAZY_RAW_BUDGET_BYTES, LAZY_GZIP_BUDGET_BYTES)) {
    failures.push(`Lazy chunk ${group.key} is over the budget in desk/scripts/check-bundle.ts.`);
  }
}

const allRows = [...counted].sort().map(measure);
printGroup("total", allRows, null);

if (failures.length > 0) {
  for (const failure of failures) console.error(failure);
  process.exit(1);
}
