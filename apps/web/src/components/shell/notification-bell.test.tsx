import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import { API, server } from "@/test/msw";
import { Providers } from "@/test/render";
import { NotificationBell } from "./notification-bell";

const list = {
  unread: 1,
  items: [
    {
      id: "00000000-0000-4000-8000-000000000001",
      type: "high_overtime",
      department_id: "d1",
      payload: { target_date: "2026-12-03", ot_p50: 9.14 },
      read_at: null,
      created_at: "2026-12-02T23:00:00Z",
    },
    {
      id: "00000000-0000-4000-8000-000000000002",
      type: "model_candidate",
      department_id: null,
      payload: { version: "v-2" },
      read_at: "2026-12-01T10:00:00Z",
      created_at: "2026-12-01T09:00:00Z",
    },
  ],
};

describe("NotificationBell", () => {
  it("shows the unread count, the items and marks all read", async () => {
    const marked: unknown[] = [];
    server.use(
      http.get(`${API}/v1/notifications`, () => HttpResponse.json(list)),
      http.post(`${API}/v1/notifications/read`, async ({ request }) => {
        marked.push(await request.json());
        return HttpResponse.json({ updated: 1 });
      }),
    );
    render(<NotificationBell />, { wrapper: Providers });
    const button = await screen.findByRole("button", { name: /1 unread notification/ });
    fireEvent.pointerDown(button, { button: 0, ctrlKey: false });
    expect(
      await screen.findByText(/High overtime forecast for Dec 3, 2026: about 9.1 hours/),
    ).toBeTruthy();
    expect(screen.getByText("Model candidate v-2 is ready to review")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Mark all as read" }));
    await waitFor(() => expect(marked).toEqual([{ ids: [], all: true }]));
  });

  it("puts the badge number in the button's name above nine unread", async () => {
    server.use(
      http.get(`${API}/v1/notifications`, () => HttpResponse.json({ ...list, unread: 12 })),
    );
    render(<NotificationBell />, { wrapper: Providers });
    const button = await screen.findByRole("button", { name: /12 unread notifications/ });
    expect(button.textContent).toBe("12");
  });

  it("shows the full count above 99, so the badge text stays in the button's name", async () => {
    server.use(
      http.get(`${API}/v1/notifications`, () => HttpResponse.json({ ...list, unread: 100 })),
    );
    render(<NotificationBell />, { wrapper: Providers });
    const button = await screen.findByRole("button", { name: /100 unread notifications/ });
    expect(button.textContent).toBe("100");
  });
});
