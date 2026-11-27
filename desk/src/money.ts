/** Display helpers. Rao stays an integer string. USD is that amount times a TAO price. */

import { RAO_PER_TAO } from "./cohort.ts";

export type PriceUnit = "tao" | "usd";

export function formatTao(rao: string | null): string {
  if (rao === null || !/^-?\d+$/.test(rao)) return "not stored";
  const negative = rao.startsWith("-");
  const abs = BigInt(negative ? rao.slice(1) : rao);
  const whole = abs / RAO_PER_TAO;
  const fraction = (abs % RAO_PER_TAO).toString().padStart(9, "0").replace(/0+$/, "");
  const text = fraction === "" ? `${whole}` : `${whole}.${fraction}`;
  return negative && abs !== 0n ? `-${text}` : text;
}

export function formatUsd(rao: string | null, priceUsd: string | null): string {
  if (rao === null) return "not stored";
  const amount = usdFromRao(rao, priceUsd);
  return amount ?? "unavailable";
}

export function usdFromRao(rao: string, priceUsd: string | null): string | null {
  if (priceUsd === null || !/^-?\d+$/.test(rao)) return null;
  const price = /^(\d+)(?:\.(\d+))?$/.exec(priceUsd);
  if (price === null) return null;
  const scale = (price[2] ?? "").length;
  const priceInt = BigInt(`${price[1]}${price[2] ?? ""}`);
  if (priceInt <= 0n) return null;
  const negative = rao.startsWith("-");
  const abs = BigInt(negative ? rao.slice(1) : rao);
  const divisor = RAO_PER_TAO * 10n ** BigInt(scale);
  const cents = (abs * priceInt * 100n + divisor / 2n) / divisor;
  const sign = negative && abs !== 0n ? "-" : "";
  if (cents >= 1n) {
    return `${sign}${cents / 100n}.${(cents % 100n).toString().padStart(2, "0")}`;
  }
  const micro = (abs * priceInt * 1_000_000n + divisor / 2n) / divisor;
  if (micro === 0n) return "0.00";
  const fraction = (micro % 1_000_000n).toString().padStart(6, "0").replace(/0+$/, "");
  return `${sign}${micro / 1_000_000n}.${fraction}`;
}

export function priceText(rao: string | null, unit: PriceUnit, priceUsd: string | null): string {
  return unit === "usd" ? formatUsd(rao, priceUsd) : formatTao(rao);
}
