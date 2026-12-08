<script lang="ts">
  import type { Row, SortKey } from "../../cohort.ts";
  import { priceText, type PriceUnit } from "../../money.ts";

  let {
    rows,
    sort,
    unit,
    priceUsd,
    selected,
    page,
    pages,
    from,
    total,
    alpha,
    ranked,
    excluded,
    unscored,
    onchoose,
    onpage,
  }: {
    rows: Row[];
    sort: SortKey;
    unit: PriceUnit;
    priceUsd: string | null;
    selected: number | null;
    page: number;
    pages: number;
    from: string;
    total: number;
    alpha: number;
    ranked: number;
    excluded: number;
    unscored: number;
    onchoose: (lifecycleId: number) => void;
    onpage: (page: number) => void;
  } = $props();

  const reserveLabel = $derived(unit === "usd" ? "Reserve (USD)" : "Reserve (TAO)");
  const spotLabel = $derived(unit === "usd" ? "Spot (USD)" : "Spot (TAO)");

  function show(rao: string | null): string {
    return priceText(rao, unit, priceUsd);
  }
</script>

<div class="panel table-wrap">
  <div class="table-scroll">
    <table>
      <caption>Order: {sort}. Cohort {alpha} alpha, {ranked} ranked, {excluded} excluded, {unscored} unscored. Showing {from} of {total}.</caption>
      <thead>
        <tr>
          <th>Rank</th><th>Netuid</th><th>Name</th><th>State</th><th>{reserveLabel}</th><th>{spotLabel}</th><th>Score</th>
        </tr>
      </thead>
      <tbody>
        {#each rows as row (row.lifecycle_id)}
          <tr class:selected={row.lifecycle_id === selected} tabindex="0" role="button" aria-label={`SN${row.netuid}`} aria-pressed={row.lifecycle_id === selected} onclick={() => onchoose(row.lifecycle_id)} onkeydown={(event) => { if (event.key === "Enter") onchoose(row.lifecycle_id); }}>
            <td>{row.rank ?? "withheld"}</td>
            <td>SN{row.netuid}</td>
            <td>{row.name ?? "not stored"}</td>
            <td>{row.state}</td>
            <td title={row.reserve_rao ?? "not stored"}>{show(row.reserve_rao)}</td>
            <td title={row.spot_rao ?? "not stored"}>{show(row.spot_rao)}</td>
            <td>{row.score ?? "withheld"}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
  <div class="row-cards">
    {#each rows as row (row.lifecycle_id)}
      <button type="button" class="row-card" class:selected={row.lifecycle_id === selected} aria-pressed={row.lifecycle_id === selected} onclick={() => onchoose(row.lifecycle_id)}>
        <strong>SN{row.netuid} · {row.name ?? "not stored"}</strong>
        <span>Rank {row.rank ?? "withheld"} · {row.state} · score {row.score ?? "withheld"}</span>
        <span>{reserveLabel} {show(row.reserve_rao)} · {spotLabel} {show(row.spot_rao)}</span>
      </button>
    {/each}
  </div>
  <div class="pager">
    <button type="button" onclick={() => onpage(page - 1)} disabled={page === 0}>Previous</button>
    <button type="button" onclick={() => onpage(page + 1)} disabled={page >= pages - 1}>Next</button>
    <span class="note">Page {page + 1} of {pages}</span>
  </div>
</div>
