import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { api, ApiError, request } from "../../src/lib/api";
import GenerateReport from "../../src/features/GenerateReport";
const code = "Ab3dE9xZ";
describe("network and durable report intent", () => {
  it("sanitizes non-JSON gateway errors and never retries creation", async () => {
    const fetcher = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response("<html>gateway</html>", { status: 502 }));
    await expect(api.create("https://example.org")).rejects.toMatchObject({
      status: 502,
    });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
  it("retains contract error status and code", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      Response.json(
        {
          error: { message: "Unavailable", code: "DEPENDENCY_UNAVAILABLE" },
          served_by: "api-1",
        },
        { status: 503 },
      ),
    );
    await expect(request("/api/v1/links")).rejects.toMatchObject({
      message: "Unavailable",
      status: 503,
      code: "DEPENDENCY_UNAVAILABLE",
    });
  });
  it("reuses one key after an uncertain submission, without automatic duplicates", async () => {
    vi.spyOn(api, "links").mockResolvedValue({
      items: [],
      has_more: false,
      next_cursor: null,
      served_by: "api-1",
    });
    const submit = vi
      .spyOn(api, "generate")
      .mockRejectedValueOnce(new ApiError("Uncertain", 503))
      .mockImplementation(async (c, k) => ({
        code: c,
        job_id: k,
        status_url: "/reports/" + k,
        served_by: "api-1",
      }));
    const close = vi.fn();
    render(
      <BrowserRouter>
        <GenerateReport
          initialCode={code}
          onClose={close}
          onAccepted={() => {}}
        />
      </BrowserRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Generate report" }));
    await screen.findByRole("alert");
    expect(submit).toHaveBeenCalledTimes(1);
    const first = submit.mock.calls[0];
    expect(first[0]).toBe(code);
    expect(first[1]).toMatch(/^[a-f0-9]{8}-[a-f0-9]{4}-4/);
    expect(JSON.parse(sessionStorage.getItem("linqo-report-intent")!).key).toBe(
      first[1],
    );
    fireEvent.click(screen.getByRole("button", { name: "Retry same request" }));
    await waitFor(() => expect(close).toHaveBeenCalled());
    expect(submit.mock.calls[1]).toEqual(first);
    expect(sessionStorage.getItem("linqo-report-intent")).toBeNull();
  });
  it("restores an unresolved intent across dialog reopening", async () => {
    const key = "12345678-1234-4123-8123-123456789abc";
    sessionStorage.setItem(
      "linqo-report-intent",
      JSON.stringify({ code, key }),
    );
    const submit = vi
      .spyOn(api, "generate")
      .mockRejectedValue(new Error("offline"));
    render(
      <BrowserRouter>
        <GenerateReport
          initialCode="Z9xY8wV7"
          onClose={() => {}}
          onAccepted={() => {}}
        />
      </BrowserRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Retry same request" }));
    await screen.findByRole("alert");
    expect(submit).toHaveBeenCalledWith(code, key);
  });
});
