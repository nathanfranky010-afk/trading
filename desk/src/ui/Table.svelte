<script lang="ts" generics="Row extends object">
  import type { Snippet } from "svelte";

  import { ariaSort, type SortState } from "./sort.ts";

  type Column = {
    id: string;
    label: string;
    numeric?: boolean;
    sortable?: boolean;
    cell: Snippet<[Row]>;
  };

  let {
    caption,
    columns,
    rows,
    rowKey,
    sort = null,
    onSort,
  }: {
    caption: string;
    columns: readonly Column[];
    rows: readonly Row[];
    rowKey: (row: Row) => string | number;
    sort?: SortState;
    onSort?: (id: string) => void;
  } = $props();

  let active = $state(0);

  const tabStop = $derived(rows.length === 0 ? 0 : Math.min(active, rows.length - 1));

  function marker(columnId: string): string {
    const state = ariaSort(sort, columnId);
    if (state === "ascending") return "↑";
    if (state === "descending") return "↓";
    return "";
  }

  function onRowKey(event: KeyboardEvent, index: number) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const body = (event.currentTarget as HTMLTableRowElement).parentElement;
    const all = body ? [...body.querySelectorAll("tr")] : [];
    if (all.length === 0) return;
    const next =
      event.key === "ArrowDown"
        ? Math.min(index + 1, all.length - 1)
        : event.key === "ArrowUp"
          ? Math.max(index - 1, 0)
          : event.key === "Home"
            ? 0
            : event.key === "End"
              ? all.length - 1
              : null;
    if (next === null) return;
    event.preventDefault();
    active = next;
    all[next]?.focus();
  }
</script>

<div class="wrap">
  <table>
    <caption>{caption}</caption>
    <thead>
      <tr>
        {#each columns as column (column.id)}
          <th
            class:num={column.numeric}
            scope="col"
            aria-sort={column.sortable ? ariaSort(sort, column.id) : undefined}
          >
            {#if column.sortable}
              <button type="button" class="sort" onclick={() => onSort?.(column.id)}>
                {column.label}
                <span class="marker" aria-hidden="true">{marker(column.id)}</span>
              </button>
            {:else}
              {column.label}
            {/if}
          </th>
        {/each}
      </tr>
    </thead>
    <tbody>
      {#each rows as row, index (rowKey(row))}
        <!-- eslint-disable-next-line svelte/a11y-no-noninteractive-tabindex, svelte/a11y-no-noninteractive-element-interactions -- Rows take a roving tab stop so arrow keys can move through the blotter. They are not buttons, and Enter does not activate them. -->
        <tr
          tabindex={index === tabStop ? 0 : -1}
          onfocus={() => (active = index)}
          onkeydown={(event) => onRowKey(event, index)}
        >
          {#each columns as column (column.id)}
            <td class:num={column.numeric}>{@render column.cell(row)}</td>
          {/each}
        </tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  .wrap {
    overflow: visible;
    border: 1px solid var(--color-border);
    border-radius: var(--radius-lg);
    background: var(--color-surface);
    box-shadow: var(--shadow-1);
  }

  table {
    width: 100%;
    border-collapse: collapse;
  }

  caption {
    padding: var(--space-3) var(--space-4);
    color: var(--color-text-secondary);
    font-size: var(--font-size-xs);
    text-align: left;
  }

  th,
  td {
    padding: var(--space-2) var(--space-3);
    border-top: 1px solid var(--color-border);
    color: var(--color-text);
    font-size: var(--font-size-xs);
    font-weight: 400;
    text-align: left;
    white-space: nowrap;
  }

  th {
    color: var(--color-text-secondary);
    font-weight: var(--font-weight-medium);
  }

  .num {
    text-align: right;
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums lining-nums;
  }

  tbody tr {
    cursor: default;
  }

  tbody tr:hover {
    background: var(--color-row-hover);
  }

  tbody tr:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: -2px;
    background: var(--color-accent-dim);
  }

  .sort {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    width: 100%;
    margin: 0;
    padding: 0;
    color: inherit;
    font: inherit;
    font-weight: inherit;
    text-align: inherit;
    background: transparent;
    border: 0;
    border-radius: var(--radius-sm);
    cursor: pointer;
  }

  th.num .sort {
    justify-content: flex-end;
  }

  .sort:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }

  .marker {
    display: inline-block;
    min-width: 0.8em;
    font-family: var(--font-mono);
  }
</style>
