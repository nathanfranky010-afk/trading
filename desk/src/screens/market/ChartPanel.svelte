<script lang="ts">
  import { cursorSlot, plot, type Candle } from "../../chart.ts";
  import { priceText, type PriceUnit } from "../../money.ts";

  let {
    candles,
    representation = $bindable(),
    basis = $bindable(),
    range,
    interval,
    cursor,
    stepMs,
    note,
    unit,
    priceUsd,
    demo,
    onrange,
    onbasis,
    oncursor,
  }: {
    candles: Candle[];
    representation: "line" | "candle";
    basis: string;
    range: string;
    interval: string;
    cursor: number;
    stepMs: number;
    note: string;
    unit: PriceUnit;
    priceUsd: string | null;
    demo: boolean;
    onrange: (range: string) => void;
    onbasis: (basis: string) => void;
    oncursor: (step: number) => void;
  } = $props();

  let canvas = $state<HTMLCanvasElement | null>(null);
  const slot = $derived(cursorSlot(candles, cursor));
  const point = $derived(candles[slot]);
  const unitName = $derived(unit === "usd" ? "USD" : "TAO");

  $effect(() => {
    if (!canvas) return;
    plot(canvas, candles, representation, slot, stepMs);
  });

  function shown(value: string | null): string {
    return priceText(value, unit, priceUsd);
  }
</script>

<div class="chart-controls" role="group" aria-label="Chart range">
  <!-- eslint-disable-next-line svelte/require-each-key -- A key changes which DOM nodes Svelte reuses. This list is replaced together and has no per-row state. -->
  {#each ["1h", "4h", "24h"] as item}
    <button type="button" aria-pressed={range === item} onclick={() => onrange(item)}>Range {item}</button>
  {/each}
</div>
<p>Range {range}. Candle interval {interval}. Basis {basis === "spot_state" ? "spot" : basis === "executed_trade" ? "executed trade" : "quote"}.</p>
<div class="chart-controls">
  <button type="button" aria-pressed={representation === "line"} onclick={() => (representation = "line")}>Line</button>
  <button type="button" aria-pressed={representation === "candle"} onclick={() => (representation = "candle")}>Candle</button>
  <button type="button" aria-pressed={basis === "spot_state"} onclick={() => onbasis("spot_state")}>Spot</button>
  <button type="button" aria-pressed={basis === "executed_trade"} onclick={() => onbasis("executed_trade")}>Executed trade</button>
  <button type="button" aria-pressed={basis === "quote"} onclick={() => onbasis("quote")}>Quote</button>
</div>
<canvas bind:this={canvas} tabindex="0" aria-label="Price chart. Use the arrow keys to move the readout." onkeydown={(event) => { if (event.key === "ArrowLeft") { event.preventDefault(); oncursor(-1); } if (event.key === "ArrowRight") { event.preventDefault(); oncursor(1); } }}></canvas>
{#if note}<p>{note}</p>{/if}
{#if point}
  <p class="readout">Time {point.bucket_start}. Close {shown(point.close_price_rao)} {unitName}.{#if demo && unit === "usd"} Synthetic conversion.{/if}</p>
{/if}
<table class="points">
  <caption>Text alternative for the chart. Prices in {unitName}.</caption>
  <thead><tr><th>Time (UTC)</th><th>Open</th><th>High</th><th>Low</th><th>Close</th></tr></thead>
  <tbody>
    <!-- eslint-disable-next-line svelte/require-each-key -- A key changes which DOM nodes Svelte reuses. This list is replaced together and has no per-row state. -->
    {#each candles as candle}
      <tr>
        <td>{candle.bucket_start}</td>
        <td>{shown(candle.open_price_rao)}</td>
        <td>{shown(candle.high_price_rao)}</td>
        <td>{shown(candle.low_price_rao)}</td>
        <td>{shown(candle.close_price_rao)}</td>
      </tr>
    {/each}
  </tbody>
</table>
