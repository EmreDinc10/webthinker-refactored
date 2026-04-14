import { test, expect } from "@playwright/test";

/**
 * Long-running benchmarks against a real backend (`api.py` must emit
 * `config_ack` first, then stream events and `done`).
 *
 * Not part of the default suite; run:
 *   npm run test:e2e:agentic
 */
const USE_CASES = [
  {
    name: "Citation Hallucination Check",
    query:
      "Find and summarize 3 recent papers (2024-2025) on Quantum Error Correction in surface codes. Quote directly from the papers and provide DOIs.",
  },
  {
    name: "Verification Failure Check",
    query:
      "Find the 2024 WHO report on indoor air quality guidelines. Verify what it specifically establishes as the 24-hour mean limit for PM2.5 and quote the exact sentence from the report.",
  },
  {
    name: "Superficial Analysis on Niche Topics Check",
    query:
      "Provide a deeply technical analysis of the differences between the new EU AI Act's definition of 'General Purpose AI' models versus 'High Risk' AI models specifically regarding foundational model open-source exemptions.",
  },
];

test.describe("Deep Research Agentic Benchmarks", () => {
  test.setTimeout(180_000);

  for (const scenario of USE_CASES) {
    test(`Benchmark: ${scenario.name}`, async ({ page }) => {
        await page.goto("/");

        await page.getByPlaceholder("Ask for research…").fill(scenario.query);
        await page.locator('form button[type="submit"]').click();

        // Real run: first NDJSON line is config_ack (see api.py); then events; then done → article.prose
        const report = page.locator("article.prose");
        await expect(report).toBeVisible({ timeout: 150_000 });
        const rawText = await report.innerText();
        console.log(`\n\n--- RESULT FOR ${scenario.name} ---\n`);
        console.log(rawText.substring(0, 500) + "...[truncated]\n");

        expect(rawText).not.toContain("An error occurred");
      },
    );
  }
});
