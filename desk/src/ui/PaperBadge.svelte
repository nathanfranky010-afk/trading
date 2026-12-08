<script lang="ts">
  // The visible word is the marker. The rest of the sentence is for assistive tech.
</script>

<strong class="paper">PAPER<span class="sr-only"> trading only. No live execution.</span></strong>

<style>
  .paper {
    display: inline-flex;
    align-items: center;
    padding: var(--space-1) var(--space-3);
    border: 2px solid var(--color-warning);
    border-radius: var(--radius-sm);
    background: var(--color-surface);
    color: var(--color-warning);
    font-size: var(--font-size-xs);
    font-weight: var(--font-weight-bold);
    letter-spacing: 0.14em;
    line-height: var(--line-tight);
  }

  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    border: 0;
  }
</style>
