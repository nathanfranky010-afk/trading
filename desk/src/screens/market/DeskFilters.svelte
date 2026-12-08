<script lang="ts">
  import type { SortKey, StatusFilter } from "../../cohort.ts";
  import type { PriceUnit } from "../../money.ts";
  import { REFRESH_MS } from "../../state/refresh-loop.ts";

  let {
    query = $bindable(),
    status = $bindable(),
    reserveText = $bindable(),
    sort = $bindable(),
    auto,
    onauto,
    searchBox = $bindable<HTMLInputElement | null>(null),
    loading,
    demo,
    atDefaults,
    unit,
    usdAvailable,
    onfilter,
    onreserve,
    onclear,
    onrefresh,
    ondemo,
    onunit,
  }: {
    query: string;
    status: StatusFilter;
    reserveText: string;
    sort: SortKey;
    auto: boolean;
    onauto: (auto: boolean) => void;
    searchBox: HTMLInputElement | null;
    loading: boolean;
    demo: boolean;
    atDefaults: boolean;
    unit: PriceUnit;
    usdAvailable: boolean;
    onfilter: () => void;
    onreserve: (value: string) => void;
    onclear: () => void;
    onrefresh: () => void;
    ondemo: () => void;
    onunit: (unit: PriceUnit) => void;
  } = $props();

  const statuses = ["all", "ranked", "excluded", "unscored"] as const;
</script>

<form class="controls panel" onsubmit={(event) => event.preventDefault()}>
  <label>Search name or netuid
    <input bind:this={searchBox} bind:value={query} oninput={onfilter} placeholder="Name, 7, or SN7" autocomplete="off" />
  </label>
  <fieldset>
    <legend>Status</legend>
    <!-- eslint-disable-next-line svelte/require-each-key -- A key changes which DOM nodes Svelte reuses. This list is replaced together and has no per-row state. -->
    {#each statuses as item}
      <label><input type="radio" name="status" value={item} checked={status === item} onchange={() => { status = item; onfilter(); }} /> {item}</label>
    {/each}
  </fieldset>
  <label>Minimum reserve (TAO)
    <input value={reserveText} inputmode="decimal" oninput={(event) => onreserve(event.currentTarget.value)} />
  </label>
  <label>Sort
    <select bind:value={sort} onchange={onfilter}>
      <option value="rank">Rank</option>
      <option value="reserve">Reserve (rao)</option>
      <option value="netuid">Netuid</option>
    </select>
  </label>
  <div class="field">Prices
    <div class="chart-controls" style="padding: 0">
      <button type="button" aria-pressed={unit === "tao"} onclick={() => onunit("tao")}>TAO</button>
      <button type="button" aria-pressed={unit === "usd"} disabled={!usdAvailable} onclick={() => onunit("usd")}>USD</button>
    </div>
  </div>
  <button type="button" onclick={onclear} disabled={atDefaults}>Clear</button>
  <button type="button" onclick={onrefresh}>{loading ? "Loading" : "Refresh"}</button>
  <label class="check"><input type="checkbox" checked={auto} onchange={(event) => onauto(event.currentTarget.checked)} /> Auto-refresh every {REFRESH_MS / 1000} seconds</label>
  <button type="button" onclick={ondemo}>{demo ? "Use warehouse" : "Demo data"}</button>
</form>
