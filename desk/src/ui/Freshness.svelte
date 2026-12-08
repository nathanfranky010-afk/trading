<script lang="ts">
  import { formatAsOfEt, freshnessLabel, type FreshnessState } from "./format.ts";

  let { state, asOf }: { state: FreshnessState; asOf: Date | string | number | null } = $props();

  const label = $derived(freshnessLabel(state));
  const when = $derived(formatAsOfEt(asOf));
  const iso = $derived.by(() => {
    if (asOf === null || asOf === "") return undefined;
    const date = asOf instanceof Date ? asOf : new Date(asOf);
    return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
  });
</script>

<span class="fresh {state}" role="status">
  <span class="word">{label}</span>
  <time datetime={iso}>{when}</time>
</span>

<style>
  .fresh {
    display: inline-flex;
    align-items: baseline;
    gap: var(--space-2);
    padding: var(--space-1) var(--space-3);
    border: 1px solid var(--color-border);
    border-radius: var(--radius-pill);
    background: var(--color-surface);
    color: var(--color-text-secondary);
    font-size: var(--font-size-xs);
  }

  .word {
    color: var(--color-text);
    font-weight: var(--font-weight-bold);
    letter-spacing: 0.06em;
    text-transform: uppercase;
  }

  .live .word {
    color: var(--color-positive);
  }

  .stale .word {
    color: var(--color-warning);
  }

  .offline {
    border-style: dashed;
  }

  time {
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
  }
</style>
