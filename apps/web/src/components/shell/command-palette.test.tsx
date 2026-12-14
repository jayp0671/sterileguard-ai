import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { navFor } from "@/lib/nav";
import { Providers } from "@/test/render";
import { CommandPalette } from "./app-shell";

const push = vi.fn();
const setTheme = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
  usePathname: () => "/app",
}));
vi.mock("next-themes", () => ({
  useTheme: () => ({ theme: "light", resolvedTheme: "light", setTheme }),
}));

// jsdom has neither; cmdk measures the list and scrolls the selected item into view.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
Element.prototype.scrollIntoView ??= () => {};

const sections = navFor(["supervisor"], { showDevOnly: false });

function Harness({ initiallyOpen = false }: { initiallyOpen?: boolean }) {
  const [open, setOpen] = useState(initiallyOpen);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Open palette
      </button>
      <CommandPalette open={open} onOpenChange={setOpen} sections={sections} />
    </>
  );
}

// SG-28 regression: on v1.0.1 opening the palette threw "Cannot read properties of undefined
// (reading 'subscribe')" because the cmdk items had no <Command> root.
describe("CommandPalette", () => {
  it("opens without crashing and lists pages and theme commands", async () => {
    render(<Harness />, { wrapper: Providers });
    fireEvent.click(screen.getByRole("button", { name: "Open palette" }));
    const dialog = await screen.findByRole("dialog", { name: "Command palette" });
    expect(dialog).toBeVisible();
    expect(screen.getByPlaceholderText("Go to a page or run a command")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Open recent shifts/ })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Dark theme/ })).toBeInTheDocument();
  });

  it("filters as you type and runs the selected command", async () => {
    render(<Harness initiallyOpen />, { wrapper: Providers });
    const input = await screen.findByPlaceholderText("Go to a page or run a command");
    fireEvent.change(input, { target: { value: "dark" } });
    expect(screen.queryByRole("option", { name: /Open recent shifts/ })).toBeNull();
    fireEvent.click(screen.getByRole("option", { name: /Dark theme/ }));
    expect(setTheme).toHaveBeenCalledWith("dark");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows the empty state when nothing matches", async () => {
    render(<Harness initiallyOpen />, { wrapper: Providers });
    const input = await screen.findByPlaceholderText("Go to a page or run a command");
    fireEvent.change(input, { target: { value: "zzzz-no-such-command" } });
    expect(await screen.findByText("No matches.")).toBeInTheDocument();
  });

  it("navigates to a page", async () => {
    render(<Harness initiallyOpen />, { wrapper: Providers });
    fireEvent.click(await screen.findByRole("option", { name: /Open recent shifts/ }));
    expect(push).toHaveBeenCalledWith("/app/history");
  });
});
