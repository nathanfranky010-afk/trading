<script lang="ts">
  import { tick, type Snippet } from "svelte";

  type Tab = { id: string; label: string; panel: Snippet };

  let { label, tabs }: { label: string; tabs: readonly Tab[] } = $props();

  const uid = $props.id();
  let selectedId = $state<string | null>(null);
  const selected = $derived(selectedId ?? tabs[0]?.id ?? "");

  function tabId(id: string): string {
    return `${uid}-tab-${id}`;
  }

  function panelId(id: string): string {
    return `${uid}-panel-${id}`;
  }

  async function select(id: string, focus: boolean) {
    selectedId = id;
    if (!focus) return;
    await tick();
    document.getElementById(tabId(id))?.focus();
  }

  function onKey(event: KeyboardEvent, index: number) {
    if (event.altKey || event.ctrlKey || event.metaKey || tabs.length === 0) return;
    const next =
      event.key === "ArrowRight"
        ? (index + 1) % tabs.length
        : event.key === "ArrowLeft"
          ? (index - 1 + tabs.length) % tabs.length
          : event.key === "Home"
            ? 0
            : event.key === "End"
              ? tabs.length - 1
              : null;
    if (next === null) return;
    event.preventDefault();
    const tab = tabs[next];
    if (!tab) return;
    void select(tab.id, true);
  }
</script>

<div class="tabs">
  <div role="tablist" aria-label={label}>
    {#each tabs as tab, index (tab.id)}
      <button
        type="button"
        role="tab"
        id={tabId(tab.id)}
        aria-selected={selected === tab.id}
        aria-controls={panelId(tab.id)}
        tabindex={selected === tab.id ? 0 : -1}
        onclick={() => select(tab.id, false)}
        onkeydown={(event) => onKey(event, index)}
      >
        {tab.label}
      </button>
    {/each}
  </div>
  {#each tabs as tab (tab.id)}
    <div
      role="tabpanel"
      id={panelId(tab.id)}
      aria-labelledby={tabId(tab.id)}
      tabindex={selected === tab.id ? 0 : undefined}
      hidden={selected !== tab.id}
    >
      {@render tab.panel()}
    </div>
  {/each}
</div>

<style>
  .tabs {
    border: 1px solid var(--color-border);
    border-radius: var(--radius-lg);
    background: var(--color-surface);
    box-shadow: var(--shadow-1);
  }

  [role="tablist"] {
    display: flex;
    gap: var(--space-1);
    padding: var(--space-2);
    border-bottom: 1px solid var(--color-border);
  }

  [role="tab"] {
    margin: 0;
    padding: var(--space-2) var(--space-4);
    color: var(--color-text-secondary);
    font: inherit;
    font-size: var(--font-size-sm);
    font-weight: var(--font-weight-medium);
    background: transparent;
    border: 0;
    border-bottom: 2px solid transparent;
    border-radius: var(--radius-sm) var(--radius-sm) 0 0;
    cursor: pointer;
  }

  [role="tab"][aria-selected="true"] {
    color: var(--color-text);
    font-weight: var(--font-weight-bold);
    border-bottom-color: var(--color-accent);
  }

  [role="tab"]:focus-visible,
  [role="tabpanel"]:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }

  [role="tabpanel"] {
    padding: var(--space-4);
    color: var(--color-text);
  }

  [role="tabpanel"][hidden] {
    display: none;
  }
</style>
