<script lang="ts">
  let { keys }: { keys: readonly string[] } = $props();
</script>

<span class="group">
  {#each keys as key, index (index)}
    {#if index > 0}<span class="sep">+</span>{/if}
    <kbd>{key}</kbd>
  {/each}
</span>

<style>
  .group {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
  }

  kbd {
    display: inline-block;
    min-width: 1.4em;
    padding: 0 var(--space-2);
    border: 1px solid var(--color-border);
    border-radius: var(--radius-sm);
    background: var(--color-surface-raised);
    box-shadow: var(--shadow-1);
    color: var(--color-text);
    font-family: var(--font-mono);
    font-size: var(--font-size-xs);
    font-weight: var(--font-weight-medium);
    line-height: 1.6;
    text-align: center;
  }

  .sep {
    color: var(--color-text-tertiary);
    font-size: var(--font-size-xs);
  }
</style>
