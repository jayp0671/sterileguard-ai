import axe from "axe-core";
import { expect } from "vitest";

/**
 * SG-28 Part C: axe on a rendered component (jsdom), failing on serious or critical WCAG 2.2 AA
 * violations. jsdom has no layout, so color-contrast is left to the Playwright journey checks.
 */
export async function expectNoSeriousAxeViolations(container: Element): Promise<void> {
  const results = await axe.run(container, {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
    rules: { "color-contrast": { enabled: false } },
  });
  const blocking = results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map(
      (v) =>
        `${v.impact} ${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(" | ")})`,
    );
  expect(blocking).toEqual([]);
}
