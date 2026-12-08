/** In-flight desk read and the 12 second loop. Auto follows the checkbox. */

import { RefreshLoop } from "./refresh-loop.ts";

export const refreshLoop = new RefreshLoop();

export const refreshControl = $state({
  auto: false,
});

export function mountRefresh(run: () => void): () => void {
  return refreshLoop.start(run, () => refreshControl.auto);
}
