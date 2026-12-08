<script lang="ts">
  import Button from "../../ui/Button.svelte";
  import Freshness from "../../ui/Freshness.svelte";

  let { blockTime, onsignIn }: { blockTime: string | null; onsignIn: () => void } = $props();
</script>

<div class="session">
  <Freshness state="stale" asOf={blockTime} />
  <p role="alert">Session expired. Sign in to resume.</p>
  <Button variant="primary" onclick={onsignIn}>Sign in</Button>
</div>

<style>
  .session {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
    margin: 0 0 var(--space-4);
    padding: var(--space-3) var(--space-4);
    border: 1px solid var(--color-warning);
    border-radius: var(--radius-lg);
    background: color-mix(in srgb, var(--color-warning) 14%, var(--color-surface));
    color: var(--color-text);
  }

  p {
    margin: 0;
    flex: 1 1 16rem;
    font-weight: var(--font-weight-medium);
  }
</style>
