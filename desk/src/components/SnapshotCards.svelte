<script lang="ts">
  let {
    blockNumber,
    blockTime,
    ranked,
    coverage,
  }: {
    blockNumber: number | null;
    blockTime: string | null;
    ranked: number;
    coverage: string;
  } = $props();
</script>

<section class="cards" aria-label="Snapshot">
  <p><span>Stored head</span><strong>{blockNumber ?? "withheld"}</strong></p>
  <p><span>Decision time</span><strong>{blockTime ?? "withheld"}</strong></p>
  <p><span>Ranked</span><strong>{ranked}</strong></p>
  <p><span>Coverage</span><strong>{coverage}</strong></p>
</section>
