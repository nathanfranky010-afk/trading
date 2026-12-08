<script lang="ts">
  import { onMount } from "svelte";

  import { ApiError, getJson } from "./api.ts";
  import { intervalForRange, intervalMs, latestIndex, withinRange, type Candle } from "./chart.ts";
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
  import DeskFilters from "./components/DeskFilters.svelte";
  import DeskNav from "./components/DeskNav.svelte";
  import EvidencePanel from "./components/EvidencePanel.svelte";
  import SnapshotCards from "./components/SnapshotCards.svelte";
  import SubnetTable from "./components/SubnetTable.svelte";
  import { DEMO_LABEL, DEMO_TAO_USD, demoCandles, demoRows } from "./demo.ts";
  import type { PriceUnit } from "./money.ts";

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
  let searchBox = $state<HTMLInputElement | null>(null);
  let unit = $state<PriceUnit>("tao");
  let taoUsd = $state<string | null>(null);
  let taoUsdNote = $state("TAO/USD has not been read.");
  let ticket = 0;
  let current: AbortController | null = null;

  const filtered = $derived(
    rows
      .filter((row) => matchesQuery(row, query) && matchesStatus(row, status) && matchesReserve(row, appliedRao))
      .sort((left, right) => compareRows(left, right, sort)),
  );
  const view = $derived(visiblePage(filtered, page));
  const chosen = $derived(rows.find((row) => row.lifecycle_id === selected) ?? null);
  const shownCandles = $derived(withinRange(candles, range, decisionTime()));
  const stepMs = $derived(intervalMs(candleInterval));
  const atDefaults = $derived(
    query === "" && status === "all" && reserveText === "" && appliedRao === null && sort === "rank" && page === 0 && range === "1h" && representation === "line" && basis === "spot_state",
  );
  const showing = $derived(filtered.length === 0 ? "0" : `${view.page * PAGE_SIZE + 1}–${view.page * PAGE_SIZE + view.slice.length}`);

  function decisionTime(): string | null {
    return demo ? "2026-11-27T15:00:00Z" : blockTime;
  }

  function candleIntervalFor(item: string): string {
    return intervalForRange(item) ?? "5m";
  }

  function focusLatest(series: readonly Candle[]) {
    cursor = latestIndex(withinRange(series, range, decisionTime()));
  }

  function link(path: string): string {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- params.set() writes the query string. SvelteURLSearchParams would change how that update propagates.
    const params = new URLSearchParams();
    if (selected !== null) params.set("lifecycle", String(selected));
    if (path === "/desk" && demo) params.set("demo", "1");
    const text = params.toString();
    return text ? `${path}?${text}` : path;
  }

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
      const next = demoCandles(range);
      candles = next;
      candleInterval = candleIntervalFor(range);
      focusLatest(next);
      chartNote = "Synthetic candles. One bucket is omitted so the line breaks.";
      signalRow = null;
      factors = [];
      components = [];
      detailNote = "Synthetic selection. No stored signal.";
      taoUsd = DEMO_TAO_USD;
      taoUsdNote = "Synthetic. Not a market print.";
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
      await readQuote(control.signal, mine);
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

  async function readQuote(signal: AbortSignal, mine: number) {
    try {
      const quote = await getJson<{ available: boolean; price_usd: string | null; source: string | null }>("/v1/desk/tao-usd", signal);
      if (mine !== ticket) return;
      taoUsd = quote.available ? quote.price_usd : null;
      taoUsdNote = quote.available && quote.source ? `From ${quote.source}.` : "Unavailable. Prices stay in TAO.";
      if (!quote.available) unit = "tao";
    } catch {
      if (mine !== ticket) return;
      taoUsd = null;
      taoUsdNote = "Unavailable. Prices stay in TAO.";
      unit = "tao";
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
      const interval = candleIntervalFor(range);
      const series = await getJson<{ items: Candle[]; note: string | null }>(
        `/v1/candles?lifecycle_id=${lifecycleId}&interval=${encodeURIComponent(interval)}&basis=${encodeURIComponent(basis)}`,
        signal,
      );
      if (mine !== ticket) return;
      candles = series.items;
      candleInterval = interval;
      chartNote = series.note ?? (series.items.length === 0 ? `No closed ${interval} ${basis} candles.` : "");
      focusLatest(series.items);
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
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- params.set() writes the query string. SvelteURLSearchParams would change how that update propagates.
    const params = new URLSearchParams(location.search);
    params.set("lifecycle", String(lifecycleId));
    if (demo) params.set("demo", "1");
    history.replaceState(null, "", `${location.pathname}?${params}`);
    if (window.matchMedia("(max-width: 760px)").matches) {
      queueMicrotask(() => document.getElementById("evidence")?.focus());
    }
    if (demo) {
      const next = demoCandles(range);
      candles = next;
      candleInterval = candleIntervalFor(range);
      focusLatest(next);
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
      const next = demoCandles(range);
      candles = next;
      candleInterval = candleIntervalFor(range);
      focusLatest(next);
    } else {
      void refresh();
    }
  }

  function setRange(item: string) {
    range = item;
    if (demo) {
      const next = demoCandles(item);
      candles = next;
      candleInterval = candleIntervalFor(item);
      focusLatest(next);
    } else if (selected) void refresh();
  }

  function setBasis(item: string) {
    basis = item;
    if (item === "quote") {
      candles = [];
      chartNote = "Quote candles are not stored.";
    }
    if (!demo && selected) void refresh();
  }

  function setUnit(next: PriceUnit) {
    if (next === "usd" && taoUsd === null) return;
    unit = next;
  }

  function toggleDemo() {
    demo = !demo;
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- params.set() and params.delete() write the query string. SvelteURLSearchParams would change how that update propagates.
    const params = new URLSearchParams(location.search);
    if (demo) params.set("demo", "1");
    else {
      params.delete("demo");
      rows = [];
      candles = [];
      signalRow = null;
      factors = [];
      components = [];
      counts = { ranked: 0, excluded: 0, unscored: 0, alpha: 0 };
      coverage = "Coverage has not been read.";
      blockNumber = null;
      blockHash = null;
      blockTime = null;
      taoUsd = null;
      taoUsdNote = "TAO/USD has not been read.";
      unit = "tao";
    }
    history.replaceState(null, "", `${location.pathname}?${params}`);
    void refresh();
  }

  function moveCursor(step: number) {
    const last = Math.max(shownCandles.length - 1, 0);
    cursor = Math.min(Math.max(cursor + step, 0), last);
  }

  function tally(source: Row[]): ScreenCounts {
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

</script>

<div class="desk" aria-busy={loading}>
  {#if demo}
    <p class="banner" role="status">{DEMO_LABEL}</p>
  {/if}
  <DeskNav {link} quote={taoUsd ?? "withheld"} quoteNote={taoUsdNote} />
  <SnapshotCards {blockNumber} {blockTime} ranked={counts.ranked} {coverage} />
  <p class="identity">Snapshot {blockNumber ?? "withheld"} {blockHash ?? "hash withheld"}. Score {SCORE_VERSION}. A missing reserve is not zero. Rows with no stored reserve are left out of a minimum-reserve filter.</p>
  {#if loading && rows.length === 0}
    <p class="status" role="status">Loading the stored snapshot.</p>
  {:else if loading}
    <p class="status" role="status">Refreshing the snapshot.</p>
  {/if}
  {#if problem}
    <p class="problem" role="alert">{rows.length ? `Showing the last snapshot. ${problem}` : problem} <button type="button" onclick={() => void refresh()}>Retry</button></p>
  {/if}

  <DeskFilters
    bind:query
    bind:status
    bind:reserveText
    bind:sort
    bind:auto
    bind:searchBox
    {loading}
    {demo}
    {atDefaults}
    {unit}
    usdAvailable={taoUsd !== null}
    onfilter={() => (page = 0)}
    onreserve={applyReserve}
    onclear={clearFilters}
    onrefresh={() => void refresh()}
    ondemo={toggleDemo}
    onunit={setUnit}
  />
  {#if reserveError}<p class="problem" role="alert">{reserveError} The previous result set is unchanged.</p>{/if}
  {#if !loading && rows.length === 0 && !problem}<p class="empty">No subnet rows are stored for this snapshot.</p>{/if}
  {#if !loading && rows.length > 0 && filtered.length === 0}<p class="empty">No row matches. Clear the search or choose another status.</p>{/if}

  <div class="split">
    <SubnetTable
      rows={view.slice}
      {sort}
      {unit}
      priceUsd={taoUsd}
      {selected}
      page={view.page}
      pages={view.pages}
      from={showing}
      total={filtered.length}
      alpha={counts.alpha}
      ranked={counts.ranked}
      excluded={counts.excluded}
      unscored={counts.unscored}
      onchoose={choose}
      onpage={(next) => (page = next)}
    />
    <EvidencePanel
      {chosen}
      candles={shownCandles}
      bind:representation
      bind:basis
      {range}
      interval={candleInterval}
      {cursor}
      {stepMs}
      {chartNote}
      {unit}
      priceUsd={taoUsd}
      {demo}
      {signalRow}
      {factors}
      {components}
      {detailNote}
      weights={WEIGHTS}
      onrange={setRange}
      onbasis={setBasis}
      oncursor={moveCursor}
    />
  </div>
  <footer>Research signals. Not trading instructions. Public subnet tables use name search, a sortable grid, an interval, a chart form, and a point readout. Those controls are here so a stored cohort can be scanned. The paper colors and wording are BTIS. Execution stays off.</footer>
</div>
