<script lang="ts">
  import { formatSignedChange } from "./format.ts";

  let { value, digits = 2 }: { value: number | null; digits?: number } = $props();

  const change = $derived(formatSignedChange(value, digits));
</script>

<span class="chg {change.direction}">{change.text}</span>

<style>
  .chg {
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums lining-nums;
    font-feature-settings: "tnum" 1;
    white-space: nowrap;
  }

  .up {
    color: var(--color-positive);
  }

  .down {
    color: var(--color-negative);
  }

  .flat,
  .missing {
    color: var(--color-text-secondary);
  }
</style>
