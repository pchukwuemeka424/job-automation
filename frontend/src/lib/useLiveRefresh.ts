"use client";

import { useEffect, useRef } from "react";

type LiveRefreshOptions = {
  intervalMs?: number;
  enabled?: boolean;
};

/**
 * Keeps a screen live by re-running `refresh` on an interval while the tab is
 * visible and immediately whenever the window regains focus.
 */
export function useLiveRefresh(
  refresh: () => Promise<unknown> | void,
  options: LiveRefreshOptions = {}
) {
  const { intervalMs = 5000, enabled = true } = options;
  const fnRef = useRef(refresh);
  const inFlightRef = useRef(false);

  useEffect(() => {
    fnRef.current = refresh;
  }, [refresh]);

  useEffect(() => {
    if (!enabled) return;

    const run = async () => {
      if (inFlightRef.current) return;
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      inFlightRef.current = true;
      try {
        await fnRef.current();
      } catch {
        // Background refresh errors are non-fatal; keep existing UI state.
      } finally {
        inFlightRef.current = false;
      }
    };

    const timer = window.setInterval(run, intervalMs);
    const onFocus = () => {
      void run();
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") {
        void run();
      }
    };

    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [intervalMs, enabled]);
}
