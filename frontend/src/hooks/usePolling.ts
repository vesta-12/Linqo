import { useCallback, useEffect, useRef, useState } from "react";
// Loads once, then again every `interval` ms after the previous load finished,
// so requests never overlap. Previous data stays until new data replaces it.
// Waits while the tab is hidden and refreshes as soon as it is visible again.
export function usePolling<T>(
  load: (signal: AbortSignal) => Promise<T>,
  interval: number,
) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const latest = useRef(load);
  latest.current = load;
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let running = false;
    let waitingForVisible = false;
    const run = async () => {
      running = true;
      setLoading(true);
      try {
        const value = await latest.current(signal);
        if (signal.aborted) return;
        setData(value);
        setError("");
      } catch (e) {
        if (signal.aborted) return;
        setData(undefined);
        setError(e instanceof Error ? e.message : "Request failed.");
      } finally {
        running = false;
      }
      setLoading(false);
      timer = setTimeout(tick, interval);
    };
    const tick = () => {
      if (document.hidden) waitingForVisible = true;
      else void run();
    };
    const onVisible = () => {
      if (document.hidden || !waitingForVisible || running) return;
      waitingForVisible = false;
      void run();
    };
    document.addEventListener("visibilitychange", onVisible);
    void run();
    return () => {
      controller.abort();
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [interval, revision]);
  const refresh = useCallback(() => setRevision((v) => v + 1), []);
  return { data, error, loading, refresh };
}
