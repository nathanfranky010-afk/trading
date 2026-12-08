<script lang="ts">
  import type { Snippet } from "svelte";
  import type { HTMLButtonAttributes } from "svelte/elements";

  type Variant = "primary" | "secondary" | "ghost" | "danger";
  type Size = "sm" | "md";

  type Props = Omit<HTMLButtonAttributes, "children"> & {
    variant?: Variant;
    size?: Size;
    loading?: boolean;
    children?: Snippet;
  };

  let {
    variant = "secondary",
    size = "md",
    loading = false,
    disabled = false,
    type = "button",
    class: className = "",
    children,
    ...rest
  }: Props = $props();
</script>

<button {...rest} {type} class="btn {variant} {size} {className}" disabled={disabled || loading} aria-busy={loading}>
  {#if loading}<span class="spin" aria-hidden="true"></span>{/if}
  {#if children}{@render children()}{/if}
  {#if loading}<span class="sr-only">Loading</span>{/if}
</button>

<style>
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: var(--space-2);
    margin: 0;
    font: inherit;
    font-weight: var(--font-weight-medium);
    line-height: var(--line-tight);
    color: var(--color-text);
    background: var(--color-surface-raised);
    border: 1px solid var(--color-border);
    border-radius: var(--radius-md);
    cursor: pointer;
    white-space: nowrap;
  }

  .btn.md {
    padding: var(--space-2) var(--space-4);
    font-size: var(--font-size-md);
  }

  .btn.sm {
    padding: var(--space-1) var(--space-3);
    font-size: var(--font-size-xs);
  }

  .btn.primary {
    color: var(--color-on-accent);
    background: var(--color-accent);
    border-color: var(--color-accent);
  }

  .btn.primary:hover:not(:disabled) {
    background: var(--color-accent-hover);
    border-color: var(--color-accent-hover);
  }

  .btn.secondary:hover:not(:disabled),
  .btn.ghost:hover:not(:disabled) {
    border-color: var(--color-text-secondary);
  }

  .btn.ghost {
    background: transparent;
    border-color: transparent;
  }

  .btn.danger {
    color: var(--color-on-accent);
    background: var(--color-negative);
    border-color: var(--color-negative);
  }

  .btn.danger:hover:not(:disabled) {
    background: var(--color-negative-hover);
    border-color: var(--color-negative-hover);
  }

  .btn:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }

  .btn:disabled {
    cursor: not-allowed;
    color: var(--color-disabled);
    background: var(--color-surface);
    border-color: var(--color-border);
  }

  .spin {
    width: 0.8em;
    height: 0.8em;
    border: 2px solid color-mix(in srgb, currentColor 35%, transparent);
    border-top-color: currentColor;
    border-radius: var(--radius-pill);
    animation: ui-spin 0.7s linear infinite;
  }

  @media (prefers-reduced-motion: reduce) {
    .spin {
      animation: none;
    }
  }

  @keyframes ui-spin {
    to {
      transform: rotate(360deg);
    }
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
