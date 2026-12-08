/** Display helpers. A gain or a loss always includes an arrow and a sign. */

export type FreshnessState = "live" | "stale" | "offline";
export type ChangeDirection = "up" | "down" | "flat" | "missing";
export type PriceUnit = "" | "TAO" | "USD";

const MISSING = "—";

const asOfFormat = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  month: "short",
  day: "numeric",
  year: "numeric",
  hour: "numeric",
  minute: "2-digit",
  hourCycle: "h12",
});

function part(parts: Intl.DateTimeFormatPart[], type: Intl.DateTimeFormatPartTypes): string {
  return parts.find((item) => item.type === type)?.value ?? "";
}

export function formatNumber(value: number | null, digits = 2): string {
  if (value === null || !Number.isFinite(value)) return MISSING;
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: true,
  })
    .format(value)
    .replaceAll("\u2212", "-");
}

export function formatPrice(value: number | null, unit: PriceUnit = "", digits = 2): string {
  if (value === null || !Number.isFinite(value)) return MISSING;
  if (unit === "USD") {
    const amount = formatNumber(Math.abs(value), digits);
    return value < 0 ? `-$${amount}` : `$${amount}`;
  }
  const amount = formatNumber(value, digits);
  return unit === "TAO" ? `${amount} TAO` : amount;
}

export function formatSignedChange(value: number | null, digits = 2): { text: string; direction: ChangeDirection } {
  if (value === null || !Number.isFinite(value)) return { text: MISSING, direction: "missing" };
  const amount = formatNumber(Math.abs(value), digits);
  if (amount === formatNumber(0, digits)) return { text: amount, direction: "flat" };
  if (value > 0) return { text: `↑ +${amount}`, direction: "up" };
  return { text: `↓ \u2212${amount}`, direction: "down" };
}

export function formatAsOfEt(value: Date | string | number | null): string {
  if (value === null || value === "") return "as of unknown";
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "as of unknown";
  const parts = asOfFormat.formatToParts(date);
  const month = part(parts, "month");
  const day = part(parts, "day");
  const year = part(parts, "year");
  const hour = part(parts, "hour");
  const minute = part(parts, "minute");
  const dayPeriod = part(parts, "dayPeriod").replaceAll(".", "").toUpperCase();
  return `as of ${month} ${day}, ${year}, ${hour}:${minute} ${dayPeriod} ET`;
}

export function freshnessLabel(state: FreshnessState): string {
  if (state === "live") return "Live";
  if (state === "stale") return "Stale";
  return "Offline";
}
