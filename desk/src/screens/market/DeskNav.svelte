<script lang="ts">
  import { NAV } from "../../nav.ts";

  let {
    link,
    quote,
    quoteNote,
  }: {
    link: (path: string) => string;
    quote: string;
    quoteNote: string;
  } = $props();
</script>

<header class="top">
  <div class="brand">
    <div>
      <p class="mark">BTIS</p>
      <h1>Market desk</h1>
      <p class="sub">Paper research. No live order control.</p>
    </div>
    <p class="quote-chip">
      <span>TAO/USD</span>
      <strong>{quote}</strong>
      <span>{quoteNote}</span>
    </p>
  </div>
  <nav class="nav" aria-label="Research">
    <!-- eslint-disable-next-line svelte/require-each-key -- A key changes which DOM nodes Svelte reuses. This list is replaced together and has no per-row state. -->
    {#each NAV as [label, href, purpose]}
      <a href={link(href)} aria-current={href === "/desk" ? "page" : undefined} title={purpose}>{label}</a>
    {/each}
  </nav>
</header>
