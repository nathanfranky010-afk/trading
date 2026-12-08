import { mount, unmount, type Component } from "svelte";

import App from "./App.svelte";
import "./desk.css";

const target = document.getElementById("desk");

function isKit(hash: string): boolean {
  return hash === "#/kit" || hash.startsWith("#/kit/");
}

let current: Record<string, never> | null = null;
let mode: "desk" | "kit" | null = null;
let ticket = 0;

function titleFor(next: "desk" | "kit"): string {
  return next === "kit" ? "Component kit · Market desk" : "Market desk";
}

function show(component: Component, next: "desk" | "kit") {
  if (!target) return;
  if (current) unmount(current);
  current = mount(component, { target }) as Record<string, never>;
  mode = next;
  document.title = titleFor(next);
}

async function showKit(mine: number) {
  const loaded = await import("./ui/Kit.svelte");
  if (mine !== ticket) return;
  show(loaded.default, "kit");
}

function route() {
  const mine = ++ticket;
  if (isKit(location.hash)) {
    if (mode !== "kit") void showKit(mine);
    return;
  }
  if (mode !== "desk") show(App, "desk");
}

if (target) {
  addEventListener("hashchange", route);
  route();
}
