<script lang="ts">
  import type { Snippet } from "svelte";

  type Tone = "neutral" | "accent" | "positive" | "negative" | "warning" | "info";

  let { tone = "neutral", children }: { tone?: Tone; children?: Snippet } = $props();
</script>

<span class="badge {tone}">
  {#if children}{@render children()}{/if}
</span>

<style>
  .badge {
    display: inline-flex;
    align-items: center;
    padding: 0 var(--space-2);
    border: 1px solid var(--color-border);
    border-radius: var(--radius-pill);
    background: var(--color-surface);
    color: var(--color-text);
    font-size: var(--font-size-2xs);
    font-weight: var(--font-weight-medium);
    letter-spacing: 0.04em;
    line-height: 1.7;
    text-transform: uppercase;
  }

  .accent {
    color: var(--color-accent);
    border-color: var(--color-accent);
  }

  .positive {
    color: var(--color-positive);
    border-color: var(--color-positive);
  }

  .negative {
    color: var(--color-negative);
    border-color: var(--color-negative);
  }

  .warning {
    color: var(--color-warning);
    border-color: var(--color-warning);
  }

  .info {
    color: var(--color-info);
    border-color: var(--color-info);
  }
</style>
