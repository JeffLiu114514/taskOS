import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

const API_BASE = "http://127.0.0.1:8001";

type GeneratedCase = {
  id: string;
  kind: string;
  input?: Record<string, unknown>;
  preconditions?: Record<string, unknown>;
  actions?: Array<Record<string, unknown>>;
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

test("generated suite case: publish_schedule_block_requires_explicit_confirmation", async ({ page, request }) => {
  const fixtureCase = loadCase("publish_schedule_block_requires_explicit_confirmation");
  const settings = (fixtureCase.preconditions?.settings ?? {}) as Record<string, unknown>;

  await request.post(`${API_BASE}/connectors/google-calendar/connect`);
  for (const [key, value] of Object.entries(settings)) {
    const response = await request.patch(`${API_BASE}/settings/${key}`, {
      data: { value_json: value },
    });
    expect(response.ok()).toBeTruthy();
  }

  const confirmAction = fixtureCase.actions?.find((action) => action.type === "confirm");
  if (!confirmAction) {
    throw new Error("Missing confirm action in publish fixture case");
  }

  const inputResponse = await request.post(`${API_BASE}/inputs/manual`, {
    data: fixtureCase.input,
  });
  expect(inputResponse.ok()).toBeTruthy();
  const input = (await inputResponse.json()) as { input_id: string };

  const draftResponse = await request.post(`${API_BASE}/inputs/${input.input_id}/analyze`);
  expect(draftResponse.ok()).toBeTruthy();
  const draft = (await draftResponse.json()) as { draft_id: string };

  const confirmResponse = await request.post(`${API_BASE}/drafts/${draft.draft_id}/confirm`, {
    data: confirmAction,
  });
  expect(confirmResponse.ok()).toBeTruthy();
  const workItem = (await confirmResponse.json()) as { id: string };

  const optionsResponse = await request.post(`${API_BASE}/work-items/${workItem.id}/schedule-options`);
  expect(optionsResponse.ok()).toBeTruthy();
  const options = (await optionsResponse.json()) as Array<Record<string, unknown>>;
  expect(options.length).toBeGreaterThan(0);

  const scheduleResponse = await request.post(`${API_BASE}/work-items/${workItem.id}/schedule`, {
    data: options[0],
  });
  expect(scheduleResponse.ok()).toBeTruthy();

  try {
    await page.goto(`/calendar?workItemId=${workItem.id}`);
    const drawer = page.locator(".drawer-detail");
    await expect(drawer).toContainText(String(fixtureCase.expected.work_item_title));

    const beforePublishResponse = await request.get(`${API_BASE}/schedule-blocks`);
    const beforePublishBlocks = (await beforePublishResponse.json()) as Array<{
      work_item_id: string;
      payload: Record<string, unknown>;
    }>;
    const blockBeforePublish = beforePublishBlocks.find((block) => block.work_item_id === workItem.id);
    expect(blockBeforePublish).toBeTruthy();
    expect(blockBeforePublish?.payload.external_calendar).toBeUndefined();

    await drawer.getByRole("button", { name: "发布到 Google Calendar" }).click();
    const dialog = page.locator(".overlay-card").filter({ hasText: "发布到 Google Calendar" }).first();
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText(
      "这会为当前选中的日程块记录一个本地占位发布结果，不会创建真实的 Google Calendar 事件。",
    );

    const stillUnpublishedResponse = await request.get(`${API_BASE}/schedule-blocks`);
    const stillUnpublishedBlocks = (await stillUnpublishedResponse.json()) as Array<{
      work_item_id: string;
      payload: Record<string, unknown>;
    }>;
    const blockDuringDialog = stillUnpublishedBlocks.find((block) => block.work_item_id === workItem.id);
    expect(blockDuringDialog?.payload.external_calendar).toBeUndefined();

    await dialog.getByRole("button", { name: "确认发布" }).click();

    await expect
      .poll(async () => {
        const response = await request.get(`${API_BASE}/schedule-blocks`);
        const blocks = (await response.json()) as Array<{
          work_item_id: string;
          payload: {
            external_calendar?: {
              provider?: string;
              status?: string;
              calendar_id?: string;
            };
          };
        }>;
        const block = blocks.find((item) => item.work_item_id === workItem.id);
        return {
          provider: block?.payload.external_calendar?.provider ?? null,
          status: block?.payload.external_calendar?.status ?? null,
          calendarId: block?.payload.external_calendar?.calendar_id ?? null,
        };
      })
      .toEqual({
        provider: "google_calendar",
        status: String(fixtureCase.expected.publish_status),
        calendarId: String(fixtureCase.expected.calendar_id),
      });

    await expect(drawer).toContainText("已发布（本地占位）");
    await expect(drawer).toContainText(
      "这个日程块当前只是在这台机器上通过本地占位流程标记为已发布，没有创建真实的 Google Calendar 事件。",
    );
  } finally {
    await request.post(`${API_BASE}/connectors/google-calendar/disconnect`);
  }
});
