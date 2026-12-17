import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { api, ApiError, request } from "../../src/lib/api";
import GenerateReport from "../../src/features/GenerateReport";
import DailyChart, { fillDays } from "../../src/components/DailyChart";
import CreateLink, { apiUrl } from "../../src/features/CreateLink";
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
  it("discards a preserved intent and returns to the link picker", async () => {
    sessionStorage.setItem(
      "linqo-report-intent",
      JSON.stringify({ code, key: "12345678-1234-4123-8123-123456789abc" }),
    );
    vi.spyOn(api, "links").mockResolvedValue({
      items: [],
      has_more: false,
      next_cursor: null,
      served_by: "api-1",
    });
    render(
      <BrowserRouter>
        <GenerateReport
          initialCode="Z9xY8wV7"
          onClose={() => {}}
          onAccepted={() => {}}
        />
      </BrowserRouter>,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Discard and start new" }),
    );
    expect(sessionStorage.getItem("linqo-report-intent")).toBeNull();
    expect(
      await screen.findByRole("button", { name: "Generate report" }),
    ).toBeTruthy();
    expect(screen.queryByText(/Request preserved/)).toBeNull();
  });
  it.each([404, 409, 422])(
    "drops the intent on definitive %i",
    async (status) => {
      vi.spyOn(api, "links").mockResolvedValue({
        items: [],
        has_more: false,
        next_cursor: null,
        served_by: "api-1",
      });
      vi.spyOn(api, "generate").mockRejectedValue(
        new ApiError("Refused", status),
      );
      render(
        <BrowserRouter>
          <GenerateReport
            initialCode={code}
            onClose={() => {}}
            onAccepted={() => {}}
          />
        </BrowserRouter>,
      );
      fireEvent.click(screen.getByRole("button", { name: "Generate report" }));
      const alert = await screen.findByRole("alert");
      expect(alert.textContent).not.toContain("same request key");
      expect(sessionStorage.getItem("linqo-report-intent")).toBeNull();
      expect(
        screen.getByRole("button", { name: "Generate report" }),
      ).toBeTruthy();
    },
  );
  it("keeps the intent on a 503", async () => {
    vi.spyOn(api, "links").mockResolvedValue({
      items: [],
      has_more: false,
      next_cursor: null,
      served_by: "api-1",
    });
    vi.spyOn(api, "generate").mockRejectedValue(new ApiError("Down", 503));
    render(
      <BrowserRouter>
        <GenerateReport
          initialCode={code}
          onClose={() => {}}
          onAccepted={() => {}}
        />
      </BrowserRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Generate report" }));
    await screen.findByRole("alert");
    expect(sessionStorage.getItem("linqo-report-intent")).not.toBeNull();
  });
});
describe("daily chart gaps", () => {
  it("fills missing UTC days with zero", () => {
    expect(
      fillDays([
        { date: "2026-02-27", clicks: 3 },
        { date: "2026-03-02", clicks: 5 },
      ]),
    ).toEqual([
      { date: "2026-02-27", clicks: 3 },
      { date: "2026-02-28", clicks: 0 },
      { date: "2026-03-01", clicks: 0 },
      { date: "2026-03-02", clicks: 5 },
    ]);
  });
  it("draws as is when the span is over 3660 days", () => {
    const rows = [
      { date: "2000-01-01", clicks: 1 },
      { date: "2026-01-01", clicks: 1 },
    ];
    expect(fillDays(rows)).toBe(rows);
  });
  it("keeps one hover rect per day while the table keeps API rows", () => {
    const { container } = render(
      <DailyChart
        points={[
          { date: "2026-02-27", clicks: 3 },
          { date: "2026-03-02", clicks: 5 },
        ]}
      />,
    );
    expect(container.querySelectorAll("svg rect")).toHaveLength(4);
    expect(container.querySelectorAll("tbody tr")).toHaveLength(2);
  });
});
describe("create link URL encoding", () => {
  it("encodes non-ASCII URLs and leaves ASCII exactly as typed", () => {
    expect(apiUrl("https://münchen.de/")).toBe("https://xn--mnchen-3ya.de/");
    expect(apiUrl("https://example.org/ü?q=é")).toBe(
      "https://example.org/%C3%BC?q=%C3%A9",
    );
    expect(apiUrl("HTTPS://Example.org")).toBe("HTTPS://Example.org");
  });
  it("submits the encoded URL", async () => {
    const create = vi.spyOn(api, "create").mockRejectedValue(new Error("x"));
    render(<CreateLink onClose={() => {}} onCreated={() => {}} />);
    fireEvent.change(screen.getByLabelText("Destination URL"), {
      target: { value: "https://münchen.de/" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create link" }));
    await screen.findByRole("alert");
    expect(create).toHaveBeenCalledWith("https://xn--mnchen-3ya.de/");
  });
});
