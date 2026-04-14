import { test, expect } from "@playwright/test";

/**
 * Mocks the Next.js NDJSON proxy so CI does not need Python `api.py`.
 * Contract: first line must be `config_ack` with `max_search_turns` matching the request.
 */
test("homepage loads and completes a mocked research run (config_ack + done)", async ({
  page,
}) => {
  const pageErrors: Error[] = [];
  page.on("pageerror", (err) => pageErrors.push(err));

  await page.route("**/api/research-ndjson", async (route) => {
    if (route.request().method() !== "POST") {
      await route.continue();
      return;
    }
    let body: { max_search_turns?: number; query?: string };
    try {
      body = JSON.parse(route.request().postData() || "{}") as {
        max_search_turns?: number;
        query?: string;
      };
    } catch {
      await route.fulfill({
        status: 400,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Invalid JSON" }),
      });
      return;
    }
    const budget =
      typeof body.max_search_turns === "number" ? body.max_search_turns : 8;
    const ndjson =
      [
        JSON.stringify({
          type: "config_ack",
          max_search_turns: budget,
          requested: body.max_search_turns ?? null,
        }),
        JSON.stringify({
          type: "done",
          content: "# Mock report\n\nOK — stream matched **config_ack** then **done**.",
        }),
      ].join("\n") + "\n";

    await route.fulfill({
      status: 200,
      headers: { "Content-Type": "application/x-ndjson; charset=utf-8" },
      body: ndjson,
    });
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "What do you want to research",
  );

  await page.getByPlaceholder("Ask for research…").fill("What is WebThinker?");
  await page.locator('form button[type="submit"]').click();

  // Mock stream can finish in one tick (Connecting… may never paint); assert final contract instead.
  await expect(page.getByRole("article")).toContainText("Mock report", {
    timeout: 15_000,
  });

  expect(pageErrors).toHaveLength(0);
});
