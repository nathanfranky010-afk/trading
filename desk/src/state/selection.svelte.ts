/** Selected lifecycle. The market screen reads the address when it mounts. */

import { lifecycleFromSearch } from "./lifecycle.ts";

export const selection = $state({
  lifecycleId: null as number | null,
});

export function selectFromSearch(search: string): void {
  selection.lifecycleId = lifecycleFromSearch(search);
}
