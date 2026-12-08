<script lang="ts">
  import type { ScoreComponentRow, SignalFactorRow, SignalRow } from "../../api/types.ts";
  import type { Candle } from "../../chart.ts";
  import type { Row } from "../../cohort.ts";
  import type { PriceUnit } from "../../money.ts";
  import ChartPanel from "./ChartPanel.svelte";

  let {
    chosen,
    candles,
    representation = $bindable(),
    basis = $bindable(),
    range,
    interval,
    cursor,
    stepMs,
    chartNote,
    unit,
    priceUsd,
    demo,
    signalRow,
    factors,
    components,
    detailNote,
    weights,
    onrange,
    onbasis,
    oncursor,
  }: {
    chosen: Row | null;
    candles: Candle[];
    representation: "line" | "candle";
    basis: string;
    range: string;
    interval: string;
    cursor: number;
    stepMs: number;
    chartNote: string;
    unit: PriceUnit;
    priceUsd: string | null;
    demo: boolean;
    signalRow: SignalRow | null;
    factors: SignalFactorRow[];
    components: ScoreComponentRow[];
    detailNote: string;
    weights: readonly (readonly [string, string])[];
    onrange: (range: string) => void;
    onbasis: (basis: string) => void;
    oncursor: (step: number) => void;
  } = $props();

  function shown(value: string | number | boolean | null | undefined): string {
    if (value === null || value === undefined || value === "") return "withheld";
    return String(value);
  }
</script>

<section id="evidence" class="panel evidence" tabindex="-1">
  <h2>Evidence {chosen ? `SN${chosen.netuid}` : ""}</h2>
  {#if !chosen}
    <p class="empty">Select a row. The lifecycle id stays in the address.</p>
  {:else}
    <p>Lifecycle {chosen.lifecycle_id}. State {chosen.state}. Signal {chosen.signal ?? "not stored"}.</p>
    {#if chosen.state === "excluded"}<p>Excluded: {chosen.excluded_reason ?? "reason not stored"}. Missing: {chosen.missing.join(", ") || "none listed"}.</p>{/if}
    {#if chosen.missing.length && chosen.state !== "excluded"}<p>Missing: {chosen.missing.join(", ")}.</p>{/if}
    <ChartPanel
      {candles}
      bind:representation
      bind:basis
      {range}
      {interval}
      {cursor}
      {stepMs}
      note={chartNote}
      {unit}
      {priceUsd}
      {demo}
      {onrange}
      {onbasis}
      {oncursor}
    />
    <h3>Configured score weights</h3>
    <!-- eslint-disable-next-line svelte/require-each-key -- A key changes which DOM nodes Svelte reuses. This list is replaced together and has no per-row state. -->
    <ul class="weights">{#each weights as [name, weight]}<li>{name}: {weight} percent</li>{/each}</ul>
    <h3>Stored signal</h3>
    {#if signalRow}
      <p>Action {shown(signalRow.action)}. Review {shown(signalRow.validation_status)}. Quality {shown(signalRow.data_quality)}. Expires {shown(signalRow.expires_at)}. Version {shown(signalRow.input_version)}. Execution {shown(signalRow.execution_enabled)}.</p>
    {:else}
      <p>{detailNote || "No stored signal for this lifecycle."}</p>
    {/if}
    {#if factors.length}
      <!-- eslint-disable-next-line svelte/require-each-key -- A key changes which DOM nodes Svelte reuses. This list is replaced together and has no per-row state. -->
      <ul class="factors">{#each factors as factor}<li>{shown(factor.name)} value {shown(factor.value)} weight {shown(factor.weight)} contribution {shown(factor.contribution)}</li>{/each}</ul>
    {/if}
    {#if components.length}
      <h3>Score components</h3>
      <!-- eslint-disable-next-line svelte/require-each-key -- A key changes which DOM nodes Svelte reuses. This list is replaced together and has no per-row state. -->
      <ul class="factors">{#each components as component}<li>{shown(component.factor)} weight {shown(component.weight_pct)} score {shown(component.factor_score)} contribution {shown(component.contribution)}</li>{/each}</ul>
    {/if}
  {/if}
</section>
