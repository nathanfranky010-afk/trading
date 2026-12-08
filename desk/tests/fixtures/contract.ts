/**
 * Each fixture must match the generated response type, key for key.
 * A missing field, an extra field, or a different JSON type fails `npm run typecheck`.
 */

import candles15m from "./candles-15m.json" with { type: "json" };
import candles1h from "./candles-1h.json" with { type: "json" };
import candles5m from "./candles-5m.json" with { type: "json" };
import coverage from "./coverage.json" with { type: "json" };
import factors from "./factors.json" with { type: "json" };
import names from "./names.json" with { type: "json" };
import pin from "./pin.json" with { type: "json" };
import ranking from "./ranking.json" with { type: "json" };
import screen from "./screen.json" with { type: "json" };
import signals from "./signals.json" with { type: "json" };
import taoUsd from "./tao-usd.json" with { type: "json" };

import type {
  Candles,
  Coverage,
  DeskNames,
  MarketPin,
  MarketScreen,
  Ranking,
  SignalFactors,
  Signals,
  TaoUsd,
} from "../../src/api/types.ts";

type Exact<Expected, Actual> = [Expected] extends [null]
  ? [Actual] extends [null]
    ? Actual
    : never
  : [Expected] extends [readonly (infer ExpectedItem)[]]
    ? [Actual] extends [readonly (infer ActualItem)[]]
      ? [ActualItem] extends [Exact<ExpectedItem, ActualItem>]
        ? Actual
        : never
      : never
    : [Expected] extends [object]
      ? [Actual] extends [object]
        ? string extends keyof Expected
          ? [Actual] extends [Expected]
            ? Actual
            : never
          : {
              [Key in keyof Actual | keyof Expected]: Key extends keyof Expected
                ? Key extends keyof Actual
                  ? Exact<Expected[Key], Actual[Key]>
                  : never
                : never;
            }
        : never
      : [Actual] extends [Expected]
        ? Actual
        : never;

function matches<Expected>() {
  return <Actual>(value: Actual & Exact<Expected, Actual>): Actual => value;
}

export const pinFixture = matches<MarketPin>()(pin);
export const screenFixture = matches<MarketScreen>()(screen);
export const namesFixture = matches<DeskNames>()(names);
export const taoUsdFixture = matches<TaoUsd>()(taoUsd);
export const coverageFixture = matches<Coverage>()(coverage);
export const signalsFixture = matches<Signals>()(signals);
export const factorsFixture = matches<SignalFactors>()(factors);
export const rankingFixture = matches<Ranking>()(ranking);
export const candles5mFixture = matches<Candles>()(candles5m);
export const candles15mFixture = matches<Candles>()(candles15m);
export const candles1hFixture = matches<Candles>()(candles1h);

// @ts-expect-error A fixture field that is not on the response must fail typecheck.
matches<MarketPin>()({ ...pin, extra: true });
