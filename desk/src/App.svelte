<script lang="ts">
  import { onMount } from "svelte";

  import { ApiError, getJson } from "./api.ts";
  import { plot, withinRange, type Candle } from "./chart.ts";
  import {
    compareRows,
    matchesQuery,
    matchesReserve,
    matchesStatus,
    PAGE_SIZE,
    parseTaoToRao,
    visiblePage,
    type Row,
    type SortKey,
    type StatusFilter,
  } from "./cohort.ts";
  import { DEMO_LABEL, demoCandles, demoInterval, demoRows } from "./demo.ts";

  type ScreenCounts = { ranked: number; excluded: number; unscored: number; alpha: number };
  type ScreenPage = { counts: ScreenCounts; rows: Row[]; next_cursor: string | null };

  const SCORE_VERSION = "btas-score-pctrank-v1";
  const WEIGHTS = [
    ["Capital flow", "25"],
    ["Price momentum", "20"],
    ["Whale behavior", "15"],
    ["Trading volume", "15"],
    ["Liquidity", "10"],
    ["Subnet fundamentals", "10"],
    ["Market regime", "5"],
  ];
  const NAV = [
    ["Market Desk", "/desk", "Screen the stored cohort and open one lifecycle."],
    ["Signals", "/btss", "Stored strategy signals and their review state."],
    ["Backtests", "/btbs", "Stored simulation runs. No live order is sent."],
    ["Paper Log", "/btps", "Paper account, fills, and refusals."],
    ["Data Health", "/readiness", "Collection coverage, gaps, and checkpoints."],
  ] as const;

  let demo = $state(new URLSearchParams(location.search).get("demo") === "1");
  let rows = $state<Row[]>([]);
  let blockNumber = $state<number | null>(null);
  let blockHash = $state<string | null>(null);
  let blockTime = $state<string | null>(null);
  let counts = $state<ScreenCounts>({ ranked: 0, excluded: 0, unscored: 0, alpha: 0 });
  let coverage = $state("Coverage has not been read.");
  let loading = $state(false);
  let problem = $state("");
  let query = $state("");
  let status = $state<StatusFilter>("all");
  let reserveText = $state("");
  let appliedRao = $state<bigint | null>(null);
  let reserveError = $state("");
  let sort = $state<SortKey>("rank");
  let page = $state(0);
  let selected = $state<number | null>(numberParam("lifecycle"));
  let range = $state("1h");
  let representation = $state<"line" | "candle">("line");
  let basis = $state("spot_state");
  let candles = $state<Candle[]>([]);
  let chartNote = $state("");
  let candleInterval = $state("5m");
  let cursor = $state(0);
  let auto = $state(false);
  let signalRow = $state<Record<string, unknown> | null>(null);
  let factors = $state<Record<string, unknown>[]>([]);
  let components = $state<Record<string, unknown>[]>([]);
  let detailNote = $state("");
  let canvas = $state<HTMLCanvasElement | null>(null);
  let searchBox = $state<HTMLInputElement | null>(null);
  let ticket = 0;
  let current: AbortController | null = null;

  const filtered = $derived(
    rows
      .filter((row) => matchesQuery(row, query) && matchesStatus(row, status) && matchesReserve(row, appliedRao))
      .sort((left, right) => compareRows(left, right, sort)),
  );
  const view = $derived(visiblePage(filtered, page));
  const chosen = $derived(rows.find((row) => row.lifecycle_id === selected) ?? null);
  const shownCandles = $derived(withinRange(candles, range, demo ? "2026-11-27T15:00:00Z" : blockTime));
  const stepMs = $derived(candleInterval === "24h" ? 86_400_000 : candleInterval === "4h" ? 14_400_000 : candleInterval === "1h" ? 3_600_000 : candleInterval === "15m" ? 900_000 : 300_000);
  const atDefaults = $derived(
    query === "" && status === "all" && reserveText === "" && appliedRao === null && sort === "rank" && page === 0 && range === "1h" && representation === "line" && basis === "spot_state",
  );
  function link(path: string): string {
    const params = new URLSearchParams();
    if (selected !== null) params.set("lifecycle", String(selected));
    if (path === "/desk" && demo) params.set("demo", "1");
    const text = params.toString();
    return text ? `${path}?${text}` : path;
  }

  $effect(() => {
    if (!canvas) return;
    plot(canvas, shownCandles, representation, Math.min(cursor, Math.max(shownCandles.length - 1, 0)), stepMs);
  });

  onMount(() => {
    void refresh();
    const timer = setInterval(() => {
      if (auto) void refresh();
    }, 12_000);
    return () => clearInterval(timer);
  });

  async function refresh() {
    const mine = ++ticket;
    current?.abort();
    const control = new AbortController();
    current = control;
    loading = true;
    if (demo) {
      rows = demoRows();
      blockNumber = null;
      blockHash = null;
      blockTime = "2026-11-27T15:00:00Z";
      counts = tally(rows);
      coverage = "Synthetic coverage. No warehouse age.";
      candles = demoCandles(range);
      candleInterval = demoInterval(range);
      cursor = Math.max(candles.length - 1, 0);
      chartNote = "Synthetic candles. One bucket is omitted so the line breaks.";
      signalRow = null;
      factors = [];
      components = [];
      detailNote = "Synthetic selection. No stored signal.";
      problem = "";
      loading = false;
      return;
    }
    try {
      const pin = await getJson<{ block_number: number; block_hash: string; block_time: string }>("/v1/market/pin", control.signal);
      if (mine !== ticket) return;
      const loaded: Row[] = [];
      let next: string | null = null;
      let screenCounts = counts;
      do {
        const path: string = `/v1/market/screen?block=${pin.block_number}&version=${encodeURIComponent(SCORE_VERSION)}&limit=1000${next ? `&cursor=${encodeURIComponent(next)}` : ""}`;
        const screen: ScreenPage = await getJson<ScreenPage>(path, control.signal);
        if (mine !== ticket) return;
        screenCounts = screen.counts;
        loaded.push(...screen.rows.map((row: Row) => ({ ...row, name: null, missing: row.missing ?? [] })));
        next = screen.next_cursor;
      } while (next);
      const names = await getJson<{ rows: { lifecycle_id: number; name: string | null }[] }>("/v1/desk/names", control.signal);
      if (mine !== ticket) return;
      const byId = new Map(names.rows.map((row) => [row.lifecycle_id, row.name]));
      rows = loaded.map((row) => ({ ...row, name: byId.get(row.lifecycle_id) ?? null }));
      blockNumber = pin.block_number;
      blockHash = pin.block_hash;
      blockTime = pin.block_time;
      counts = screenCounts;
      coverage = await readCoverage(control.signal);
      problem = "";
      if (selected !== null) await readLifecycle(selected, control.signal, mine);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      if (mine !== ticket) return;
      if (error instanceof ApiError && error.status === 401) {
        location.assign(`/login?next=${encodeURIComponent(location.pathname + location.search)}`);
        return;
      }
      problem = error instanceof Error ? error.message : "The warehouse request failed.";
    } finally {
      if (mine === ticket) loading = false;
    }
  }

  async function readCoverage(signal: AbortSignal): Promise<string> {
    try {
      const body = await getJson<{ rows: { stream: string; last_block: number | null }[] }>("/v1/coverage", signal);
      if (body.rows.length === 0) return "No analytics checkpoint is stored.";
      return body.rows.map((row) => `${row.stream} ${row.last_block ?? "withheld"}`).join(", ");
    } catch (error) {
      if (error instanceof ApiError) return error.message;
      return "Coverage could not be read.";
    }
  }

  async function readLifecycle(lifecycleId: number, signal: AbortSignal, mine: number) {
    chartNote = "";
    detailNote = "";
    try {
      const series = await getJson<{ items: Candle[]; note: string | null }>(
        `/v1/candles?lifecycle_id=${lifecycleId}&interval=${range}&basis=${encodeURIComponent(basis)}`,
        signal,
      );
      if (mine !== ticket) return;
      candles = series.items;
      candleInterval = range;
      chartNote = series.note ?? (series.items.length === 0 ? `No closed ${range} ${basis} candles.` : "");
      cursor = Math.max(series.items.length - 1, 0);
    } catch (error) {
      if (mine !== ticket) return;
      candles = [];
      chartNote = error instanceof Error ? error.message : "Candles could not be read.";
    }
    try {
      const signals = await getJson<{ rows: Record<string, unknown>[] }>(`/v1/signals?lifecycle_id=${lifecycleId}&limit=1`, signal);
      if (mine !== ticket) return;
      signalRow = signals.rows[0] ?? null;
      const signalId = signalRow?.signal_id;
      if (typeof signalId === "string") {
        const stored = await getJson<{ rows: Record<string, unknown>[] }>(`/v1/signals/${encodeURIComponent(signalId)}/factors`, signal);
        if (mine !== ticket) return;
        factors = stored.rows;
      } else {
        factors = [];
      }
    } catch (error) {
      if (mine !== ticket) return;
      signalRow = null;
      factors = [];
      detailNote = error instanceof ApiError ? error.message : "Signals could not be read.";
    }
    try {
      const score = await getJson<{ components: Record<string, unknown>[] }>(`/v1/rankings/opportunities/${lifecycleId}`, signal);
      if (mine !== ticket) return;
      components = score.components;
    } catch {
      if (mine === ticket) components = [];
    }
  }

  function choose(lifecycleId: number) {
    selected = lifecycleId;
    const params = new URLSearchParams(location.search);
    params.set("lifecycle", String(lifecycleId));
    if (demo) params.set("demo", "1");
    history.replaceState(null, "", `${location.pathname}?${params}`);
    if (window.matchMedia("(max-width: 420px)").matches) {
      queueMicrotask(() => document.getElementById("evidence")?.focus());
    }
    if (demo) {
      candles = demoCandles(range);
      candleInterval = demoInterval(range);
      cursor = Math.max(candles.length - 1, 0);
      return;
    }
    const mine = ticket;
    if (current) void readLifecycle(lifecycleId, current.signal, mine);
  }

  function applyReserve(value: string) {
    reserveText = value;
    const parsed = parseTaoToRao(value);
    if ("error" in parsed) {
      reserveError = parsed.error;
      return;
    }
    reserveError = "";
    appliedRao = parsed.rao;
    page = 0;
  }

  function clearFilters() {
    query = "";
    status = "all";
    reserveText = "";
    appliedRao = null;
    reserveError = "";
    sort = "rank";
    page = 0;
    range = "1h";
    representation = "line";
    basis = "spot_state";
    searchBox?.focus();
    if (demo) {
      candles = demoCandles(range);
      candleInterval = demoInterval(range);
      cursor = Math.max(candles.length - 1, 0);
    } else {
      void refresh();
    }
  }

  function moveCursor(step: number) {
    const last = Math.max(shownCandles.length - 1, 0);
    cursor = Math.min(Math.max(cursor + step, 0), last);
  }

  function tally(source: Row[]) {
    return {
      ranked: source.filter((row) => row.state === "ranked").length,
      excluded: source.filter((row) => row.state === "excluded").length,
      unscored: source.filter((row) => row.state === "unscored").length,
      alpha: source.filter((row) => row.state === "ranked" || row.state === "excluded" || row.state === "unscored").length,
    };
  }

  function numberParam(name: string): number | null {
    const value = Number(new URLSearchParams(location.search).get(name));
    return Number.isInteger(value) && value > 0 ? value : null;
  }

  function shown(value: unknown): string {
    if (value === null || value === undefined || value === "") return "withheld";
    return String(value);
  }
</script>

<div class="desk" aria-busy={loading}>
  {#if demo}
    <p class="banner" role="status">{DEMO_LABEL}</p>
  {/if}
  <header>
    <p class="mark">BTIS</p>
    <div>
      <h1>Market desk</h1>
      <p>Paper research. No live order control.</p>
    </div>
  </header>
  <nav aria-label="Research">
    {#each NAV as [label, href, purpose]}
      <a href={link(href)} aria-current={href === "/desk" ? "page" : undefined} title={purpose}>{label}</a>
    {/each}
  </nav>
  <ul class="purposes">
    {#each NAV as [label, _href, purpose]}
      <li><strong>{label}.</strong> {purpose}</li>
    {/each}
  </ul>

  <section class="cards" aria-label="Snapshot">
    <p><span>Stored head</span><strong>{blockNumber ?? "withheld"}</strong></p>
    <p><span>Decision time</span><strong>{blockTime ?? "withheld"}</strong></p>
    <p><span>Ranked</span><strong>{counts.ranked}</strong></p>
    <p><span>Coverage</span><strong>{coverage}</strong></p>
  </section>
  <p class="identity">Snapshot {blockNumber ?? "withheld"} {blockHash ?? "hash withheld"}. Score {SCORE_VERSION}. A missing reserve is not zero. Rows with no stored reserve are left out of a minimum-reserve filter.</p>
  {#if problem}
    <p class="problem" role="alert">{rows.length ? `Showing the last snapshot. ${problem}` : problem} <button type="button" onclick={() => void refresh()}>Retry</button></p>
  {/if}

  <form class="controls" onsubmit={(event) => event.preventDefault()}>
    <label>Search name or netuid
      <input bind:this={searchBox} bind:value={query} oninput={() => (page = 0)} placeholder="Name, 7, or SN7" autocomplete="off" />
    </label>
    <fieldset>
      <legend>Status</legend>
      {#each ["all", "ranked", "excluded", "unscored"] as item}
        <label><input type="radio" name="status" value={item} checked={status === item} onchange={() => { status = item as StatusFilter; page = 0; }} /> {item}</label>
      {/each}
    </fieldset>
    <label>Minimum reserve (TAO)
      <input value={reserveText} inputmode="decimal" oninput={(event) => applyReserve(event.currentTarget.value)} />
    </label>
    <label>Sort
      <select bind:value={sort} onchange={() => (page = 0)}>
        <option value="rank">Rank</option>
        <option value="reserve">Reserve (rao)</option>
        <option value="netuid">Netuid</option>
      </select>
    </label>
    <button type="button" onclick={clearFilters} disabled={atDefaults}>Clear</button>
    <button type="button" onclick={() => void refresh()}>{loading ? "Loading" : "Refresh"}</button>
    <label class="check"><input type="checkbox" bind:checked={auto} /> Auto-refresh every 12 seconds</label>
    <button type="button" onclick={() => { demo = !demo; const params = new URLSearchParams(location.search); if (demo) params.set("demo", "1"); else { params.delete("demo"); rows = []; candles = []; signalRow = null; factors = []; components = []; counts = { ranked: 0, excluded: 0, unscored: 0, alpha: 0 }; coverage = "Coverage has not been read."; blockNumber = null; blockHash = null; blockTime = null; } history.replaceState(null, "", `${location.pathname}?${params}`); void refresh(); }}>{demo ? "Use warehouse" : "Demo data"}</button>
  </form>
  {#if reserveError}<p class="problem" role="alert">{reserveError} The previous result set is unchanged.</p>{/if}
  {#if !loading && filtered.length === 0}<p class="empty">No row matches. Clear the search or choose another status.</p>{/if}

  <div class="split">
    <div class="table-wrap">
      <table>
        <caption>Order: {sort}. Cohort {counts.alpha} alpha, {counts.ranked} ranked, {counts.excluded} excluded, {counts.unscored} unscored. Showing {filtered.length === 0 ? "0" : `${view.page * PAGE_SIZE + 1}–${view.page * PAGE_SIZE + view.slice.length}`} of {filtered.length}.</caption>
        <thead>
          <tr>
            <th>Rank</th><th>Netuid</th><th>Name</th><th>State</th><th>Reserve (rao)</th><th>Spot (rao)</th><th>Score</th>
          </tr>
        </thead>
        <tbody>
          {#each view.slice as row (row.lifecycle_id)}
            <tr class:selected={row.lifecycle_id === selected} tabindex="0" role="button" aria-label={`SN${row.netuid}`} aria-pressed={row.lifecycle_id === selected} onclick={() => choose(row.lifecycle_id)} onkeydown={(event) => { if (event.key === "Enter") choose(row.lifecycle_id); }}>
              <td>{row.rank ?? "withheld"}</td>
              <td>SN{row.netuid}</td>
              <td>{row.name ?? "not stored"}</td>
              <td>{row.state}</td>
              <td>{row.reserve_rao ?? "not stored"}</td>
              <td>{row.spot_rao ?? "not stored"}</td>
              <td>{row.score ?? "withheld"}</td>
            </tr>
          {/each}
        </tbody>
      </table>
      <div class="pager">
        <button type="button" onclick={() => (page = view.page - 1)} disabled={view.page === 0}>Previous</button>
        <button type="button" onclick={() => (page = view.page + 1)} disabled={view.page >= view.pages - 1}>Next</button>
      </div>
    </div>

    <section id="evidence" tabindex="-1">
      <h2>Evidence {chosen ? `SN${chosen.netuid}` : ""}</h2>
      {#if !chosen}
        <p>Select a row. The lifecycle id stays in the address.</p>
      {:else}
        <p>Lifecycle {chosen.lifecycle_id}. State {chosen.state}. Signal {chosen.signal ?? "not stored"}.</p>
        {#if chosen.state === "excluded"}<p>Excluded: {chosen.excluded_reason ?? "reason not stored"}. Missing: {chosen.missing.join(", ") || "none listed"}.</p>{/if}
        {#if chosen.missing.length && chosen.state !== "excluded"}<p>Missing: {chosen.missing.join(", ")}.</p>{/if}
        <div class="chart-controls" role="group" aria-label="Chart range">
          {#each ["1h", "4h", "24h"] as item}
            <button type="button" aria-pressed={range === item} onclick={() => { range = item; if (demo) { candles = demoCandles(item); candleInterval = demoInterval(item); cursor = Math.max(candles.length - 1, 0); } else if (selected) void refresh(); }}>Range {item}</button>
          {/each}
        </div>
        <p>Range {range}. Candle interval {candleInterval}. Basis {basis === "spot_state" ? "spot" : basis === "executed_trade" ? "executed trade" : "quote"}.</p>
        <div class="chart-controls">
          <button type="button" aria-pressed={representation === "line"} onclick={() => (representation = "line")}>Line</button>
          <button type="button" aria-pressed={representation === "candle"} onclick={() => (representation = "candle")}>Candle</button>
          <button type="button" aria-pressed={basis === "spot_state"} onclick={() => { basis = "spot_state"; if (!demo && selected) void refresh(); }}>Spot</button>
          <button type="button" aria-pressed={basis === "executed_trade"} onclick={() => { basis = "executed_trade"; if (!demo && selected) void refresh(); }}>Executed trade</button>
          <button type="button" aria-pressed={basis === "quote"} onclick={() => { basis = "quote"; candles = []; chartNote = "Quote candles are not stored."; if (!demo && selected) void refresh(); }}>Quote</button>
        </div>
        <canvas bind:this={canvas} tabindex="0" aria-label="Price chart. Use the arrow keys to move the readout." onkeydown={(event) => { if (event.key === "ArrowLeft") { event.preventDefault(); moveCursor(-1); } if (event.key === "ArrowRight") { event.preventDefault(); moveCursor(1); } }}></canvas>
        {#if chartNote}<p>{chartNote}</p>{/if}
        {#if shownCandles[cursor]}
          <p class="readout">Time {shownCandles[cursor].bucket_start}. Close {shownCandles[cursor].close_price_rao ?? "withheld"} rao.</p>
        {/if}
        <table class="points">
          <caption>Text alternative for the chart.</caption>
          <thead><tr><th>Time (UTC)</th><th>Open (rao)</th><th>High (rao)</th><th>Low (rao)</th><th>Close (rao)</th></tr></thead>
          <tbody>
            {#each shownCandles as point}
              <tr><td>{point.bucket_start}</td><td>{point.open_price_rao ?? "withheld"}</td><td>{point.high_price_rao ?? "withheld"}</td><td>{point.low_price_rao ?? "withheld"}</td><td>{point.close_price_rao ?? "withheld"}</td></tr>
            {/each}
          </tbody>
        </table>
        <h3>Configured score weights</h3>
        <ul>{#each WEIGHTS as [name, weight]}<li>{name}: {weight} percent</li>{/each}</ul>
        <h3>Stored signal</h3>
        {#if signalRow}
          <p>Action {shown(signalRow.action)}. Review {shown(signalRow.validation_status)}. Quality {shown(signalRow.data_quality)}. Expires {shown(signalRow.expires_at)}. Version {shown(signalRow.input_version)}. Execution {shown(signalRow.execution_enabled)}.</p>
        {:else}
          <p>{detailNote || "No stored signal for this lifecycle."}</p>
        {/if}
        {#if factors.length}
          <ul>{#each factors as factor}<li>{shown(factor.name)} value {shown(factor.value)} weight {shown(factor.weight)} contribution {shown(factor.contribution)}</li>{/each}</ul>
        {/if}
        {#if components.length}
          <h3>Score components</h3>
          <ul>{#each components as component}<li>{shown(component.factor)} weight {shown(component.weight_pct)} score {shown(component.factor_score)} contribution {shown(component.contribution)}</li>{/each}</ul>
        {/if}
      {/if}
    </section>
  </div>
  <footer>Research signals. Not trading instructions. Public subnet tables use name search, a sortable grid, an interval, a chart form, and a point readout. Those controls are here so a stored cohort can be scanned. The paper colors and wording are BTIS.</footer>
</div>

<style>
  :global(body) { margin: 0; background: #f3efe4; color: #1c1915; font: 14px/1.45 "Iowan Old Style", Palatino, "Palatino Linotype", serif; }
  .desk { max-width: 1280px; margin: 0 auto; padding: 1rem; }
  .banner { background: #9a3412; color: #fff8f3; padding: .6rem .8rem; font-weight: 700; }
  header { display: flex; gap: .8rem; align-items: end; }
  .mark { margin: 0; letter-spacing: .14em; font-size: 12px; }
  h1 { margin: 0; font-size: 1.6rem; font-weight: 650; }
  header p, .identity, footer { color: #57534e; }
  nav { display: flex; gap: .4rem; flex-wrap: wrap; margin: .8rem 0; }
  nav a { color: #1c1915; text-decoration: none; border: 1px solid #d6d0c4; padding: .35rem .6rem; background: #fffaf2; }
  nav a[aria-current="page"] { background: #1c1915; color: #f7f3ea; }
  .purposes { display: grid; gap: .2rem; padding: 0; margin: 0 0 .8rem; list-style: none; color: #57534e; }
  .cards { display: grid; grid-template-columns: repeat(4, 1fr); gap: .5rem; }
  .cards p, .controls, table, section, .problem, .empty { background: #fffaf2; border: 1px solid #d6d0c4; }
  .cards p { margin: 0; padding: .6rem; display: flex; flex-direction: column; }
  .cards span { color: #57534e; font-size: 12px; }
  .controls { display: flex; flex-wrap: wrap; gap: .7rem; align-items: end; padding: .7rem; margin: .7rem 0; }
  label { display: flex; flex-direction: column; gap: .2rem; font-size: 12px; }
  fieldset { border: 0; margin: 0; padding: 0; display: flex; gap: .5rem; }
  input, select, button { font: inherit; color: inherit; background: #fff; border: 1px solid #d6d0c4; padding: .35rem .45rem; }
  button { cursor: pointer; }
  button:disabled { cursor: not-allowed; color: #a8a29e; }
  button:focus-visible, a:focus-visible, input:focus-visible, select:focus-visible, tr:focus-visible, canvas:focus-visible { outline: 2px solid #9a3412; outline-offset: 2px; }
  .check { flex-direction: row; align-items: center; }
  .problem { padding: .6rem; color: #9a3412; }
  .empty { padding: .8rem; }
  .split { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(280px, .8fr); gap: .7rem; }
  .table-wrap, section { min-width: 0; }
  table { width: 100%; border-collapse: collapse; }
  caption { text-align: left; padding: .5rem; color: #57534e; }
  th, td { text-align: left; padding: .35rem .45rem; border-top: 1px solid #ece7dc; white-space: nowrap; font-variant-numeric: tabular-nums; }
  tr.selected { background: #f3e2d6; }
  tr { cursor: pointer; }
  .pager, .chart-controls { display: flex; gap: .4rem; flex-wrap: wrap; padding: .5rem; }
  canvas { width: 100%; height: 180px; background: #f7f3ea; }
  section { padding: .7rem; }
  h2, h3 { margin: .2rem 0 .4rem; }
  .points td, .points th { white-space: normal; }
  footer { margin-top: 1rem; font-size: 12px; }
  @media (max-width: 420px) {
    .cards, .split { grid-template-columns: 1fr; }
    .desk { padding: .6rem; }
    .table-wrap { overflow-x: auto; }
  }
</style>
