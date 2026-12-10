import { it, expect, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { api } from "../../src/lib/api";
import { useReportPoll } from "../../src/hooks/useReportPoll";
const pending = {
  job_id: "id",
  code: "Ab3dE9xZ",
  status: "pending" as const,
  requested_at: "2026-12-10T00:00:00Z",
  updated_at: "2026-12-10T00:00:00Z",
  served_by: "api-1",
};
it("backs off, stops terminal jobs, and cancels on unmount", async () => {
  vi.useFakeTimers();
  const get = vi
    .spyOn(api, "report")
    .mockResolvedValueOnce(pending)
    .mockResolvedValue({ ...pending, status: "completed" });
  const update = vi.fn();
  const hook = renderHook(() => useReportPoll("id", update));
  await act(async () => {});
  expect(get).toHaveBeenCalledTimes(1);
  await act(async () => vi.advanceTimersByTimeAsync(2000));
  expect(get).toHaveBeenCalledTimes(2);
  await act(async () => vi.advanceTimersByTimeAsync(30000));
  expect(get).toHaveBeenCalledTimes(2);
  hook.unmount();
  expect((get.mock.calls[0][1] as AbortSignal).aborted).toBe(true);
});
it("pauses in hidden documents and ends bounded pending observation honestly", async () => {
  vi.useFakeTimers();
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
  const get = vi.spyOn(api, "report").mockResolvedValue(pending);
  const update = vi.fn();
  const hook = renderHook(() => useReportPoll("id", update));
  await act(async () => {});
  expect(get).not.toHaveBeenCalled();
  hidden.mockReturnValue(false);
  await act(async () => vi.advanceTimersByTimeAsync(130000));
  expect(hook.result.current.state).toContain("paused after two minutes");
  expect(update.mock.calls.every(([job]) => job.status === "pending")).toBe(
    true,
  );
});
