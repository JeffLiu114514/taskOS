import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

const API_BASE = "http://127.0.0.1:8001";

type GeneratedCase = {
  id: string;
  kind: string;
  input?: Record<string, unknown>;
  preconditions?: Record<string, unknown>;
  expected: Record<string, unknown>;
};

function loadCase(caseId: string): GeneratedCase {
  const raw = readFileSync(new URL("../../../.local/generated-test-sets/taskos-mvp-minimal.json", import.meta.url), "utf8");
  const suite = JSON.parse(raw) as { cases: GeneratedCase[] };
  const found = suite.cases.find((item) => item.id === caseId);
  if (!found) {
    throw new Error(`Generated case not found: ${caseId}`);
  }
  return found;
}

test("generated suite case: auto_generate_drafts_off_no_draft", async ({ page, request }) => {
  const fixtureCase = loadCase("auto_generate_drafts_off_no_draft");
  const rawText = String(fixtureCase.input?.raw_text);

  const patchResponse = await request.patch(`${API_BASE}/settings/automation.auto_generate_drafts`, {
    data: { value_json: false },
  });
  expect(patchResponse.ok()).toBeTruthy();

  try {
    await page.goto("/calendar");
    await page.getByRole("button", { name: "捕获" }).click();
    await page.locator(".overlay-card textarea").fill(rawText);
    await page.locator(".overlay-card").getByRole("button", { name: "捕获" }).click();

    await expect(page.locator(".overlay-card")).toHaveCount(0);
    await page.goto("/inbox");
    await expect(page.locator("p").filter({ hasText: "没有待处理草稿" }).first()).toBeVisible();
    await expect(page.getByText(rawText)).toHaveCount(0);

    const draftsResponse = await request.get(`${API_BASE}/drafts?status=pending_review`);
    expect(draftsResponse.ok()).toBeTruthy();
    const drafts = (await draftsResponse.json()) as Array<{ title: { value: string } }>;
    expect(drafts.some((draft) => draft.title.value.includes(rawText))).toBeFalsy();
  } finally {
    const restoreResponse = await request.patch(`${API_BASE}/settings/automation.auto_generate_drafts`, {
      data: { value_json: true },
    });
    expect(restoreResponse.ok()).toBeTruthy();
  }
});
