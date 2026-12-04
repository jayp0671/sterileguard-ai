import { fireEvent, screen } from "@testing-library/react";
import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";
import { API, server } from "@/test/msw";
import { renderWithProviders } from "@/test/render";
import { TranslatedNote, translateTarget } from "./translated-note";

const DEPT = "00000000-0000-4000-8000-000000000003";

function answer(status: number, body: unknown) {
  let sent: unknown = null;
  server.use(
    http.post(`${API}/v1/agents/translate`, async ({ request }) => {
      sent = await request.json();
      return HttpResponse.json(body as object, { status });
    }),
  );
  return () => sent;
}

describe("TranslatedNote", () => {
  it("keeps the original and shows a labeled machine translation", async () => {
    const sent = answer(200, {
      text: "Lavadora 2 fuera de servicio",
      source: "llm",
      model: "m",
      prompt_version: "v1",
      notice: "x",
    });
    renderWithProviders(<TranslatedNote departmentId={DEPT} text="Washer 2 down" />);
    fireEvent.click(screen.getByRole("button", { name: "Translate" }));
    expect(await screen.findByText("Lavadora 2 fuera de servicio")).toBeInTheDocument();
    expect(screen.getByText("Washer 2 down")).toBeInTheDocument();
    expect(screen.getByText(/^Machine translation/)).toBeInTheDocument();
    expect(sent()).toEqual({ department_id: DEPT, text: "Washer 2 down", target: "en" });
  });

  it("says so when translation is unavailable", async () => {
    answer(200, {
      text: "Washer 2 down",
      source: "unavailable",
      model: null,
      prompt_version: "v1",
    });
    renderWithProviders(<TranslatedNote departmentId={DEPT} text="Washer 2 down" />);
    fireEvent.click(screen.getByRole("button", { name: "Translate" }));
    expect(await screen.findByText(/not available right now/)).toBeInTheDocument();
  });

  it("explains a PHI refusal without echoing anything", async () => {
    answer(422, {
      type: "https://sterileguard.dev/problems/phi-detected",
      title: "Unprocessable",
      status: 422,
      detail: "text looks like it contains identifiers (EMAIL_ADDRESS).",
    });
    renderWithProviders(<TranslatedNote departmentId={DEPT} text="Washer 2 down" />);
    fireEvent.click(screen.getByRole("button", { name: "Translate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/may contain identifiers/);
  });

  it("targets Spanish only for the Spanish UI", () => {
    expect(translateTarget("es")).toBe("es");
    expect(translateTarget("en")).toBe("en");
    expect(translateTarget("xx")).toBe("en");
  });
});
