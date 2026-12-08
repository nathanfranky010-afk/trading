/** Warehouse refresh. Twelve seconds, and only while auto is on. A new pass aborts the previous one. */

export const REFRESH_MS = 12_000;

export class RefreshLoop {
  private ticket = 0;
  private current: AbortController | null = null;

  begin(): { mine: number; signal: AbortSignal } {
    const mine = ++this.ticket;
    this.current?.abort();
    const control = new AbortController();
    this.current = control;
    return { mine, signal: control.signal };
  }

  isCurrent(mine: number): boolean {
    return mine === this.ticket;
  }

  currentTicket(): number {
    return this.ticket;
  }

  currentSignal(): AbortSignal | null {
    return this.current?.signal ?? null;
  }

  start(refresh: () => void, auto: () => boolean): () => void {
    const timer = setInterval(() => {
      if (auto()) refresh();
    }, REFRESH_MS);
    return () => clearInterval(timer);
  }
}
