<script lang="ts">
  import { onMount, type Component } from "svelte";

  import {
    ApiError,
    candles as loadCandles,
    coverage as loadCoverage,
    names as loadNames,
    opportunityRanking,
    pin as loadPin,
    screen as loadScreen,
    signalFactors as loadSignalFactors,
    signals as loadSignals,
    signInHref,
    taoUsd as loadTaoUsd,
    type ReadInit,
  } from "../../api/client.ts";
  import type { ScoreComponentRow, ScreenCounts, SignalFactorRow, SignalRow } from "../../api/types.ts";
  import { intervalForRange, intervalMs, latestIndex, withinRange, type Candle } from "../../chart.ts";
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
  } from "../../cohort.ts";
  import { DEMO_LABEL, DEMO_TAO_USD, demoCandles, demoRows } from "../../demo.ts";
  import type { PriceUnit } from "../../money.ts";
  import { applyPin, clearPin, pin } from "../../state/pin.svelte.ts";
  import { chartRange } from "../../state/range.svelte.ts";
  import { mountRefresh, refreshControl, refreshLoop } from "../../state/refresh.svelte.ts";
  import { screenScoreVersion, shownScoreVersion } from "../../state/score.ts";
  import { selectFromSearch, selection } from "../../state/selection.svelte.ts";
  import { QUOTE_UNAVAILABLE, coverageLine, quoteFromBody, stepCursor, tallyCounts } from "../../state/snapshot.ts";
  import DeskFilters from "./DeskFilters.svelte";
  import DeskNav from "./DeskNav.svelte";
  import EvidencePanel from "./EvidencePanel.svelte";
  import ScreenerTable from "./ScreenerTable.svelte";
  import SnapshotCards from "./SnapshotCards.svelte";

  const WEIGHTS = [
    ["Capital flow", "25"],
    ["Price momentum", "20"],
    ["Whale behavior", "15"],
    ["Trading volume", "15"],
    ["Liquidity", "10"],
    ["Subnet fundamentals", "10"],
    ["Market regime", "5"],
  ] as const;

  selectFromSearch(location.search);
  chartRange.value = "1h";
  clearPin();
  refreshControl.auto = false;

  let demo = $state(new URLSearchParams(location.search).get("demo") === "1");
  let rows = $state<Row[]>([]);
  let counts = $state<ScreenCounts>({ ranked: 0, excluded: 0, unscored: 0, alpha: 0, root: 0, inactive: 0 });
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
  let representation = $state<"line" | "candle">("line");
  let basis = $state("spot_state");
  let candles = $state<Candle[]>([]);
  let chartNote = $state("");
  let candleInterval = $state("5m");
  let cursor = $state(0);
  let signalRow = $state<SignalRow | null>(null);
  let factors = $state<SignalFactorRow[]>([]);
  let components = $state<ScoreComponentRow[]>([]);
  let detailNote = $state("");
  let searchBox = $state<HTMLInputElement | null>(null);
  let unit = $state<PriceUnit>("tao");
  let taoUsd = $state<string | null>(null);
  let taoUsdNote = $state("TAO/USD has not been read.");
  let sessionExpired = $state(false);
  let hasSnapshot = false;

  type SessionBannerProps = { blockTime: string | null; onsignIn: () => void };
  // Loaded only after a background 401. $state.raw keeps the constructor from being proxied.
  let SessionBanner = $state.raw<Component<SessionBannerProps> | null>(null);

  const filtered = $derived(
    rows
      .filter((row) => matchesQuery(row, query) && matchesStatus(row, status) && matchesReserve(row, appliedRao))
      .sort((left, right) => compareRows(left, right, sort)),
  );
  const view = $derived(visiblePage(filtered, page));
  const chosen = $derived(rows.find((row) => row.lifecycle_id === selection.lifecycleId) ?? null);
  const shownCandles = $derived(withinRange(candles, chartRange.value, decisionTime()));
  const stepMs = $derived(intervalMs(candleInterval));
  const atDefaults = $derived(
    query === "" &&
      status === "all" &&
      reserveText === "" &&
      appliedRao === null &&
      sort === "rank" &&
      page === 0 &&
      chartRange.value === "1h" &&
      representation === "line" &&
      basis === "spot_state",
  );
  const showing = $derived(
    filtered.length === 0 ? "0" : `${view.page * PAGE_SIZE + 1}–${view.page * PAGE_SIZE + view.slice.length}`,
  );
  const scoreLabel = $derived(shownScoreVersion(pin.scoreVersion, demo));

  function decisionTime(): string | null {
    return demo ? "2026-11-27T15:00:00Z" : pin.blockTime;
  }

  function candleIntervalFor(item: string): string {
    return intervalForRange(item) ?? "5m";
  }

  function focusLatest(series: readonly Candle[]) {
    cursor = latestIndex(withinRange(series, chartRange.value, decisionTime()));
  }

  function link(path: string): string {
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- params.set() writes the query string. SvelteURLSearchParams would change how that update propagates.
    const params = new URLSearchParams();
    if (selection.lifecycleId !== null) params.set("lifecycle", String(selection.lifecycleId));
    if (path === "/desk" && demo) params.set("demo", "1");
    const text = params.toString();
    return text ? `${path}?${text}` : path;
  }

  onMount(() => {
    void refresh("mount");
    const stop = mountRefresh(() => {
      void refresh("interval");
    });
    return () => {
      stop();
      refreshLoop.abort();
    };
  });

  function isAbort(error: unknown): boolean {
    return error instanceof Error && error.name === "AbortError";
  }

  function markSessionExpired() {
    sessionExpired = true;
    refreshControl.auto = false;
    problem = "";
    if (SessionBanner) return;
    void import("./SessionBanner.svelte").then((loaded) => {
      SessionBanner = loaded.default;
    });
  }

  function signInAgain() {
    const page = globalThis.location;
    page.assign(signInHref(page));
  }

  function quietUnauthorized(error: unknown, init: ReadInit | undefined): boolean {
    if (!(error instanceof ApiError) || error.status !== 401) return false;
    if (init?.redirectOnUnauthorized === false) markSessionExpired();
    return true;
  }

  async function refresh(trigger: "mount" | "interval" | "user" = "user") {
    const { mine, signal } = refreshLoop.begin();
    // An expired session stays on the last rows. Range, basis, filters, and Refresh use the same rule as the 12 second pass.
    const keepPage = sessionExpired || (trigger === "interval" && hasSnapshot);
    const init: ReadInit = { redirectOnUnauthorized: !keepPage };
    loading = true;
    if (demo) {
      rows = demoRows();
      pin.blockNumber = null;
      pin.blockHash = null;
      pin.blockTime = "2026-11-27T15:00:00Z";
      pin.scoreVersion = null;
      counts = tallyCounts(rows);
      coverage = "Synthetic coverage. No warehouse age.";
      const next = demoCandles(chartRange.value);
      candles = next;
      candleInterval = candleIntervalFor(chartRange.value);
      focusLatest(next);
      chartNote = "Synthetic candles. One bucket is omitted so the line breaks.";
      signalRow = null;
      factors = [];
      components = [];
      detailNote = "Synthetic selection. No stored signal.";
      taoUsd = DEMO_TAO_USD;
      taoUsdNote = "Synthetic. Not a market print.";
      problem = "";
      sessionExpired = false;
      loading = false;
      return;
    }
    try {
      const pinned = await loadPin(signal, init);
      if (!refreshLoop.isCurrent(mine)) return;
      const version = screenScoreVersion(pinned);
      const loaded: Row[] = [];
      let next: string | null = null;
      let screenCounts = counts;
      do {
        const screenPage = await loadScreen(
          signal,
          {
            block: pinned.block_number,
            version,
            limit: 1000,
            cursor: next,
          },
          init,
        );
        if (!refreshLoop.isCurrent(mine)) return;
        screenCounts = screenPage.counts;
        loaded.push(...screenPage.rows.map((row) => ({ ...row, name: null, missing: row.missing ?? [] })));
        next = screenPage.next_cursor;
      } while (next);
      const namePage = await loadNames(signal, init);
      if (!refreshLoop.isCurrent(mine)) return;
      const byId = new Map(namePage.rows.map((row) => [row.lifecycle_id, row.name]));
      rows = loaded.map((row) => ({ ...row, name: byId.get(row.lifecycle_id) ?? null }));
      applyPin(pinned);
      hasSnapshot = true;
      counts = screenCounts;
      coverage = await readCoverage(signal, init);
      await readQuote(signal, mine, init);
      problem = "";
      sessionExpired = false;
      if (selection.lifecycleId !== null) await readLifecycle(selection.lifecycleId, signal, mine, init);
    } catch (error) {
      if (isAbort(error)) return;
      if (!refreshLoop.isCurrent(mine)) return;
      if (error instanceof ApiError && error.status === 401) {
        if (keepPage) markSessionExpired();
        return;
      }
      problem = error instanceof Error ? error.message : "The warehouse request failed.";
    } finally {
      if (refreshLoop.isCurrent(mine)) loading = false;
    }
  }

  async function readQuote(signal: AbortSignal, mine: number, init: ReadInit) {
    try {
      const quote = quoteFromBody(await loadTaoUsd(signal, init));
      if (!refreshLoop.isCurrent(mine)) return;
      taoUsd = quote.priceUsd;
      taoUsdNote = quote.note;
      if (quote.resetUnit) unit = "tao";
    } catch (error) {
      if (isAbort(error) || !refreshLoop.isCurrent(mine)) return;
      if (error instanceof ApiError && error.status === 401) throw error;
      taoUsd = QUOTE_UNAVAILABLE.priceUsd;
      taoUsdNote = QUOTE_UNAVAILABLE.note;
      unit = "tao";
    }
  }

  async function readCoverage(signal: AbortSignal, init: ReadInit): Promise<string> {
    try {
      return coverageLine(await loadCoverage(signal, init));
    } catch (error) {
      if (isAbort(error) || (error instanceof ApiError && error.status === 401)) throw error;
      if (error instanceof ApiError) return error.message;
      return "Coverage could not be read.";
    }
  }

  async function readLifecycle(lifecycleId: number, signal: AbortSignal, mine: number, init?: ReadInit) {
    chartNote = "";
    detailNote = "";
    try {
      const interval = candleIntervalFor(chartRange.value);
      const series = await loadCandles(signal, { lifecycle_id: lifecycleId, interval, basis }, init);
      if (!refreshLoop.isCurrent(mine)) return;
      candles = series.items;
      candleInterval = interval;
      chartNote = series.note ?? (series.items.length === 0 ? `No closed ${interval} ${basis} candles.` : "");
      focusLatest(series.items);
    } catch (error) {
      if (isAbort(error) || !refreshLoop.isCurrent(mine) || quietUnauthorized(error, init)) return;
      candles = [];
      chartNote = error instanceof Error ? error.message : "Candles could not be read.";
    }
    try {
      const storedSignals = await loadSignals(signal, { lifecycle_id: lifecycleId, limit: 1 }, init);
      if (!refreshLoop.isCurrent(mine)) return;
      signalRow = storedSignals.rows[0] ?? null;
      const signalId = signalRow?.signal_id;
      if (typeof signalId === "string") {
        const stored = await loadSignalFactors(signal, signalId, init);
        if (!refreshLoop.isCurrent(mine)) return;
        factors = stored.rows;
      } else {
        factors = [];
      }
    } catch (error) {
      if (isAbort(error) || !refreshLoop.isCurrent(mine) || quietUnauthorized(error, init)) return;
      signalRow = null;
      factors = [];
      detailNote = error instanceof ApiError ? error.message : "Signals could not be read.";
    }
    try {
      const score = await opportunityRanking(signal, lifecycleId, init);
      if (!refreshLoop.isCurrent(mine)) return;
      components = score.components;
    } catch (error) {
      if (isAbort(error) || !refreshLoop.isCurrent(mine) || quietUnauthorized(error, init)) return;
      components = [];
    }
  }

  function choose(lifecycleId: number) {
    selection.lifecycleId = lifecycleId;
    // eslint-disable-next-line svelte/prefer-svelte-reactivity -- params.set() writes the query string. SvelteURLSearchParams would change how that update propagates.
    const params = new URLSearchParams(location.search);
    params.set("lifecycle", String(lifecycleId));
    if (demo) params.set("demo", "1");
    history.replaceState(null, "", `${location.pathname}?${params}`);
    if (window.matchMedia("(max-width: 760px)").matches) {
      queueMicrotask(() => document.getElementById("evidence")?.focus());
    }
    if (demo) {
      const next = demoCandles(chartRange.value);
      candles = next;
      candleInterval = candleIntervalFor(chartRange.value);
      focusLatest(next);
      return;
    }
    const signal = refreshLoop.currentSignal();
    if (signal) {
      void readLifecycle(lifecycleId, signal, refreshLoop.currentTicket(), {
        redirectOnUnauthorized: !sessionExpired,
      });
    }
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
    chartRange.value = "1h";
    representation = "line";
    basis = "spot_state";
    searchBox?.focus();
    if (demo) {
      const next = demoCandles(chartRange.value);
      candles = next;
      candleInterval = candleIntervalFor(chartRange.value);
      focusLatest(next);
    } else {
      void refresh();
    }
  }

  function setRange(item: string) {
    chartRange.value = item;
    if (demo) {
      const next = demoCandles(item);
      candles = next;
      candleInterval = candleIntervalFor(item);
      focusLatest(next);
    } else if (selection.lifecycleId) void refresh();
  }

  function setBasis(item: string) {
    basis = item;
    if (item === "quote") {
      candles = [];
      chartNote = "Quote candles are not stored.";
    }
    if (!demo && selection.lifecycleId) void refresh();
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
      counts = { ranked: 0, excluded: 0, unscored: 0, alpha: 0, root: 0, inactive: 0 };
      coverage = "Coverage has not been read.";
      clearPin();
      taoUsd = null;
      taoUsdNote = "TAO/USD has not been read.";
      unit = "tao";
      // Synthetic rows are not a warehouse snapshot, and demo does not carry an expired session.
      hasSnapshot = false;
      sessionExpired = false;
    }
    history.replaceState(null, "", `${location.pathname}?${params}`);
    void refresh();
  }

  function moveCursor(step: number) {
    cursor = stepCursor(cursor, shownCandles.length, step);
  }
</script>

<div class="desk" aria-busy={loading}>
  {#if sessionExpired && SessionBanner}
    <SessionBanner blockTime={pin.blockTime} onsignIn={signInAgain} />
  {/if}
  {#if demo}
    <p class="banner" role="status">{DEMO_LABEL}</p>
  {/if}
  <DeskNav {link} quote={taoUsd ?? "withheld"} quoteNote={taoUsdNote} />
  <SnapshotCards blockNumber={pin.blockNumber} blockTime={pin.blockTime} ranked={counts.ranked} {coverage} />
  <p class="identity">{`Snapshot ${pin.blockNumber ?? "withheld"} ${pin.blockHash ?? "hash withheld"}. Score ${scoreLabel}. A missing reserve is not zero. Rows with no stored reserve are left out of a minimum-reserve filter.`}</p>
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
    auto={refreshControl.auto}
    onauto={(value) => (refreshControl.auto = value)}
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
    <ScreenerTable
      rows={view.slice}
      {sort}
      {unit}
      priceUsd={taoUsd}
      selected={selection.lifecycleId}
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
      range={chartRange.value}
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
