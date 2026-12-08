<script lang="ts">
  import {
    Badge,
    Button,
    Freshness,
    Kbd,
    PaperBadge,
    SignedChange,
    Table,
    Tabs,
    cycleSort,
    formatPrice,
    sortRows,
    type SortState,
  } from "./index.ts";

  type BookRow = {
    id: string;
    name: string;
    state: string;
    tone: "accent" | "negative" | "neutral";
    price: number | null;
    change: number | null;
  };

  const book: BookRow[] = [
    { id: "7", name: "Northwind", state: "Ranked", tone: "accent", price: 0.0042, change: 0.0124 },
    { id: "18", name: "Harbor", state: "Ranked", tone: "accent", price: 0.0031, change: -0.006 },
    { id: "41", name: "Quarry", state: "Excluded", tone: "negative", price: 0.0088, change: 0 },
    { id: "12", name: "Lumen", state: "Unscored", tone: "neutral", price: null, change: null },
  ];

  const liveAt = "2026-12-08T17:47:00.000Z";
  const staleAt = "2026-12-08T15:10:00.000Z";

  let sort = $state<SortState>({ id: "change", direction: "desc" });

  const shown = $derived.by(() => {
    const current = sort;
    if (current === null) return book;
    return sortRows(
      book,
      (row) => {
        if (current.id === "name") return row.name;
        if (current.id === "state") return row.state;
        if (current.id === "price") return row.price;
        if (current.id === "change") return row.change;
        return row.id;
      },
      current.direction,
    );
  });
</script>

{#snippet nameCell(row: BookRow)}{row.name}{/snippet}
{#snippet stateCell(row: BookRow)}<Badge tone={row.tone}>{row.state}</Badge>{/snippet}
{#snippet priceCell(row: BookRow)}{formatPrice(row.price, "TAO", 4)}{/snippet}
{#snippet changeCell(row: BookRow)}<SignedChange value={row.change} digits={4} />{/snippet}
{#snippet idCell(row: BookRow)}{row.id}{/snippet}
{#snippet bookPanel()}
  <p>Stored names and paper prices. Nothing on this tab can send an order.</p>
{/snippet}
{#snippet ordersPanel()}
  <p>Paper orders only. Nothing here can send a live order.</p>
{/snippet}
{#snippet riskPanel()}
  <p>Risk is a stored decision. The desk does not sign.</p>
{/snippet}

<main class="kit">
  <header class="head">
    <div>
      <p class="kicker">BTIS</p>
      <h1>Component kit</h1>
      <p class="lede">Base controls for the paper desk. No live execution.</p>
    </div>
    <PaperBadge />
  </header>
  <p class="note"><a href="#/">Back to the market desk</a></p>

  <section aria-labelledby="kit-buttons">
    <h2 id="kit-buttons">Buttons</h2>
    <div class="row">
      <Button variant="primary">Primary</Button>
      <Button variant="secondary">Secondary</Button>
      <Button variant="ghost">Ghost</Button>
      <Button variant="danger">Danger</Button>
    </div>
    <div class="row">
      <Button variant="primary" size="sm">Primary</Button>
      <Button variant="secondary" size="sm">Secondary</Button>
      <Button variant="ghost" size="sm">Ghost</Button>
      <Button variant="danger" size="sm">Danger</Button>
    </div>
    <div class="row">
      <Button variant="primary" disabled>Disabled</Button>
      <Button variant="secondary" loading>Refresh</Button>
    </div>
  </section>

  <section aria-labelledby="kit-badges">
    <h2 id="kit-badges">Badges</h2>
    <div class="row">
      <Badge>Neutral</Badge>
      <Badge tone="accent">Accent</Badge>
      <Badge tone="positive">Positive</Badge>
      <Badge tone="negative">Negative</Badge>
      <Badge tone="warning">Warning</Badge>
      <Badge tone="info">Info</Badge>
    </div>
  </section>

  <section aria-labelledby="kit-changes">
    <h2 id="kit-changes">Changes</h2>
    <p class="note">A gain or a loss shows an arrow and a sign. Color repeats that, and a flat change has neither.</p>
    <div class="row nums">
      <SignedChange value={1.25} />
      <SignedChange value={-0.4} />
      <SignedChange value={0} />
      <SignedChange value={null} />
    </div>
  </section>

  <section aria-labelledby="kit-fresh">
    <h2 id="kit-fresh">Freshness</h2>
    <div class="row">
      <Freshness state="live" asOf={liveAt} />
      <Freshness state="stale" asOf={staleAt} />
      <Freshness state="offline" asOf={null} />
    </div>
  </section>

  <section aria-labelledby="kit-keys">
    <h2 id="kit-keys">Keys</h2>
    <p class="note">Samples only. These shortcuts are not desk commands yet.</p>
    <div class="row">
      <Kbd keys={["Ctrl", "K"]} />
      <Kbd keys={["Alt", "1"]} />
      <Kbd keys={["?"]} />
    </div>
  </section>

  <section aria-labelledby="kit-tabs">
    <h2 id="kit-tabs">Tabs</h2>
    <Tabs
      label="Kit sections"
      tabs={[
        { id: "book", label: "Book", panel: bookPanel },
        { id: "orders", label: "Orders", panel: ordersPanel },
        { id: "risk", label: "Risk", panel: riskPanel },
      ]}
    />
  </section>

  <section aria-labelledby="kit-table">
    <h2 id="kit-table">Table</h2>
    <Table
      caption="Sample book. Not a live book. Arrow keys move between rows."
      columns={[
        { id: "id", label: "ID", sortable: true, cell: idCell },
        { id: "name", label: "Name", sortable: true, cell: nameCell },
        { id: "state", label: "State", sortable: true, cell: stateCell },
        { id: "price", label: "Price", numeric: true, sortable: true, cell: priceCell },
        { id: "change", label: "Change", numeric: true, sortable: true, cell: changeCell },
      ]}
      rows={shown}
      rowKey={(row) => row.id}
      {sort}
      onSort={(id) => (sort = cycleSort(sort, id))}
    />
  </section>
</main>

<style>
  .kit {
    max-width: 960px;
    margin: 0 auto;
    padding: var(--space-5) var(--space-5) var(--space-7);
  }

  .head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--space-4);
  }

  .kicker {
    margin: 0;
    color: var(--color-accent);
    font-size: var(--font-size-2xs);
    font-weight: var(--font-weight-bold);
    letter-spacing: 0.16em;
  }

  h1 {
    margin: 0;
    font-size: var(--font-size-xl);
    font-weight: var(--font-weight-medium);
    letter-spacing: -0.02em;
  }

  h2 {
    margin: 0 0 var(--space-3);
    font-size: var(--font-size-lg);
    font-weight: var(--font-weight-medium);
  }

  .lede,
  .note {
    margin: var(--space-2) 0 0;
    color: var(--color-text-secondary);
    font-size: var(--font-size-sm);
  }

  section {
    margin-top: var(--space-6);
  }

  section .note {
    margin: 0 0 var(--space-3);
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
    margin-top: var(--space-3);
  }

  .nums {
    font-size: var(--font-size-md);
  }

  a {
    color: var(--color-accent);
  }

  a:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
</style>
