import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Report } from "../types/api";
export function useReportPoll(id: string, onUpdate: (job: Report) => void) {
  const [state, setState] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!id) {
      setState("");
      return;
    }
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let count = 0;
    const started = Date.now();
    setState("Checking report status…");
    async function tick() {
      if (Date.now() - started > 120000) {
        setState(
          "Automatic checks paused after two minutes. Resume to check again.",
        );
        return;
      }
      if (document.hidden) {
        timer = setTimeout(tick, 5000);
        return;
      }
      try {
        const job = await api.report(id, controller.signal);
        if (controller.signal.aborted) return;
        onUpdate(job);
        if (["completed", "failed"].includes(job.status)) {
          setState("");
          return;
        }
        setState("Checking this report automatically · " + job.status);
        timer = setTimeout(tick, [2000, 5000, 10000][Math.min(count++, 2)]);
      } catch (e) {
        if (!controller.signal.aborted)
          setState("Status checks paused: " + (e as Error).message);
      }
    }
    void tick();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [id, revision, onUpdate]);
  return { state, resume: () => setRevision((v) => v + 1) };
}
