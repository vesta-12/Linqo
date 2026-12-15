import { useState } from "react";
import { it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Select from "../../src/components/Select";
const options = [
  { value: "", label: "Select a link" },
  { value: "one", label: "Dm6A0001", description: "linear.app" },
  { value: "two", label: "Dm6A0002", description: "python.org" },
];
function Harness() {
  const [value, setValue] = useState("");
  return (
    <>
      <Select
        label="Link"
        value={value}
        options={options}
        onChange={setValue}
      />
      <output>{value}</output>
      <button>Outside</button>
    </>
  );
}
it("selects with arrows and Enter while keeping focus and accurate ARIA state", async () => {
  const user = userEvent.setup();
  render(<Harness />);
  const control = screen.getByRole("combobox", { name: "Link" });
  control.focus();
  await user.keyboard("{ArrowDown}{End}");
  expect(control.getAttribute("aria-expanded")).toBe("true");
  expect(
    document.getElementById(control.getAttribute("aria-activedescendant")!)
      ?.textContent,
  ).toContain("python.org");
  await user.keyboard("{Enter}");
  expect(screen.getByRole("status").textContent).toBe("two");
  expect(screen.getByRole("combobox").textContent).toContain("python.org");
  expect(document.activeElement).toBe(control);
  expect(control.getAttribute("aria-expanded")).toBe("false");
});
it("supports description typeahead and Escape without committing a value", async () => {
  const user = userEvent.setup();
  const bubbled = vi.fn();
  render(
    <div onKeyDown={bubbled}>
      <Harness />
    </div>,
  );
  const control = screen.getByRole("combobox");
  control.focus();
  await user.keyboard("py");
  expect(
    document.getElementById(control.getAttribute("aria-activedescendant")!)
      ?.textContent,
  ).toContain("python.org");
  bubbled.mockClear();
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("listbox")).toBeNull();
  expect(screen.getByRole("status").textContent).toBe("");
  expect(bubbled).not.toHaveBeenCalled();
});
it("supports pointer selection, outside dismissal and Tab without trapping focus", async () => {
  const user = userEvent.setup();
  render(<Harness />);
  const control = screen.getByRole("combobox");
  await user.click(control);
  await user.click(screen.getByRole("option", { name: /Dm6A0001/ }));
  expect(screen.getByRole("status").textContent).toBe("one");
  await user.click(control);
  fireEvent.pointerDown(screen.getByRole("button", { name: "Outside" }));
  expect(screen.queryByRole("listbox")).toBeNull();
  control.focus();
  await user.keyboard("{ArrowDown}{Tab}");
  expect(screen.queryByRole("listbox")).toBeNull();
  expect(document.activeElement).not.toBe(control);
});
