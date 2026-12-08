import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const tokens = readFileSync(new URL("./tokens.css", import.meta.url), "utf8");
const desk = readFileSync(new URL("../desk.css", import.meta.url), "utf8");

function darkBlock(): string {
  const match = tokens.match(/:root,\s*\[data-theme="dark"\]\s*\{([^}]*)\}/);
  assert.ok(match, "dark token block");
  return match[1] ?? "";
}

function value(name: string): string {
  const match = new RegExp(`--${name}:\\s*([^;]+);`).exec(darkBlock());
  assert.ok(match, name);
  return (match[1] ?? "").trim();
}

function channel(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function linear(channelValue: number): number {
  const c = channelValue / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  const [red, green, blue] = channel(hex);
  return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue);
}

function contrast(foreground: string, background: string): number {
  const hi = Math.max(luminance(foreground), luminance(background));
  const lo = Math.min(luminance(foreground), luminance(background));
  return (hi + 0.05) / (lo + 0.05);
}

test("text tokens meet WCAG AA on desk surfaces", () => {
  const text = [
    "color-text",
    "color-text-secondary",
    "color-text-tertiary",
    "color-accent",
    "color-positive",
    "color-negative",
    "color-warning",
    "color-info",
  ];
  const surfaces = ["color-canvas", "color-surface", "color-surface-raised", "color-surface-inset"];
  for (const fg of text) {
    for (const bg of surfaces) {
      const ratio = contrast(value(fg), value(bg));
      assert.ok(ratio >= 4.5, `${fg} on ${bg} is ${ratio.toFixed(2)}`);
    }
  }
  assert.ok(contrast(value("color-on-accent"), value("color-accent")) >= 4.5);
  assert.ok(contrast(value("color-on-accent"), value("color-accent-hover")) >= 4.5);
  assert.ok(contrast(value("color-on-accent"), value("color-negative")) >= 4.5);
  assert.ok(contrast(value("color-on-accent"), value("color-negative-hover")) >= 4.5);
  assert.ok(contrast(value("color-banner-text"), value("color-banner")) >= 4.5);
  assert.ok(contrast(value("color-focus"), value("color-canvas")) >= 3);
  assert.ok(contrast(value("color-focus"), value("color-surface")) >= 3);
  assert.ok(contrast(value("color-focus"), value("color-surface-raised")) >= 3);
});

test("token values are the current desk colors, with a light-theme hook and no raw colors left in desk.css", () => {
  assert.equal(value("color-canvas"), "#0c1117");
  assert.equal(value("color-surface"), "#141b24");
  assert.equal(value("color-surface-raised"), "#1b2430");
  assert.equal(value("color-surface-inset"), "#101820");
  assert.equal(value("color-border"), "#2a3544");
  assert.equal(value("color-text"), "#e7eef6");
  assert.equal(value("color-text-secondary"), "#93a0b0");
  assert.equal(value("color-accent"), "#2dd4bf");
  assert.equal(value("color-accent-dim"), "rgba(45, 212, 191, 0.14)");
  assert.equal(value("color-on-accent"), "#06221e");
  assert.equal(value("color-negative"), "#fb7185");
  assert.equal(value("color-negative-dim"), "rgba(251, 113, 133, 0.12)");
  assert.equal(value("color-warning"), "#fbbf24");
  assert.equal(value("color-disabled"), "#64748b");
  assert.equal(value("color-banner"), "#7c2d12");
  assert.equal(value("color-banner-text"), "#fff7ed");
  assert.equal(value("color-problem-text"), "#fecdd3");
  assert.equal(value("color-problem-border"), "#9f1239");
  assert.equal(value("color-canvas-sticky"), "rgba(12, 17, 23, 0.94)");
  assert.equal(value("color-row-hover"), "rgba(255, 255, 255, 0.03)");
  assert.equal(value("shadow-1"), "0 1px 0 rgba(255, 255, 255, 0.04)");
  assert.equal(value("font-size-md"), "14px");
  assert.equal(value("line-body"), "1.45");
  assert.equal(value("font-ui"), 'ui-sans-serif, system-ui, "Segoe UI", sans-serif');
  assert.equal(value("bg"), "var(--color-canvas)");
  assert.equal(value("surface"), "var(--color-surface)");
  assert.equal(value("surface-2"), "var(--color-surface-raised)");
  assert.equal(value("line"), "var(--color-border)");
  assert.equal(value("text"), "var(--color-text)");
  assert.equal(value("muted"), "var(--color-text-secondary)");
  assert.equal(value("teal"), "var(--color-accent)");
  assert.equal(value("teal-dim"), "var(--color-accent-dim)");
  assert.equal(value("danger"), "var(--color-negative)");
  assert.equal(value("danger-dim"), "var(--color-negative-dim)");
  assert.equal(value("warn"), "var(--color-warning)");
  assert.equal(value("shadow"), "var(--shadow-1)");
  assert.match(tokens, /\[data-theme="light"\]\s*\{[^}]*color-scheme:\s*light;/);
  assert.equal(desk.includes('@import "./ui/tokens.css"'), true);
  assert.equal(desk.match(/#[0-9a-fA-F]{3,8}/), null);
  assert.equal(desk.match(/rgba?\(/), null);
  assert.equal(desk.includes('font: 14px/1.45 ui-sans-serif, system-ui, "Segoe UI", sans-serif;'), true);
});
