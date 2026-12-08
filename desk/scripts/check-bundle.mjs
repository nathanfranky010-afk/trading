import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

// JS and CSS under build/assets. index.html is not counted.
// 2026-12-08, Node zlib.gzipSync: 83,485 raw bytes and 31,206 gzip bytes.
// Vite reports the JS file as 78.82 kB raw / 29.58 kB gzip.
// Raise these two numbers when a larger bundle is deliberate.
const RAW_BUDGET_BYTES = 120_000;
const GZIP_BUDGET_BYTES = 45_000;

const assetsDir = "build/assets";

function filesUnder(dir) {
  const found = [];
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) found.push(...filesUnder(path));
    else found.push(path);
  }
  return found;
}

const assets = filesUnder(assetsDir).filter((path) => path.endsWith(".js") || path.endsWith(".css"));
if (assets.length === 0) {
  console.error(`No JS or CSS files in ${assetsDir}. Run npm run build first.`);
  process.exit(1);
}

let raw = 0;
let gzip = 0;
for (const path of assets.sort()) {
  const bytes = readFileSync(path);
  const gzipBytes = gzipSync(bytes).length;
  raw += bytes.length;
  gzip += gzipBytes;
  console.log(`${path} raw ${bytes.length} gzip ${gzipBytes}`);
}

console.log(`total raw ${raw} (budget ${RAW_BUDGET_BYTES})`);
console.log(`total gzip ${gzip} (budget ${GZIP_BUDGET_BYTES})`);

if (raw > RAW_BUDGET_BYTES || gzip > GZIP_BUDGET_BYTES) {
  console.error("Bundle is over the budget in desk/scripts/check-bundle.mjs.");
  process.exit(1);
}
