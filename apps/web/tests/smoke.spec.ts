import { test, expect } from "@playwright/test";

const API_BASE = "http://127.0.0.1:8001";

test("calendar shell loads", async ({ page }) => {
  await page.goto("/calendar");
  await expect(page.getByText("TaskOS")).toBeVisible();
});

test("calendar desktop layout keeps the full week visible without horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1100 });
  await page.goto("/calendar");

  const metrics = await page.locator(".calendar-main").evaluate((node) => ({
    clientWidth: node.clientWidth,
    scrollWidth: node.scrollWidth,
  }));

  expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.clientWidth + 4);
});

test("calendar mobile layout preserves readable day columns with horizontal scroll", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/calendar");

  const calendarGrid = page.locator(".calendar-grid");
  const firstDayColumn = page.locator(".day-column").first();
  await expect(calendarGrid).toBeVisible();
  await expect(firstDayColumn).toBeVisible();

  const gridWidth = await calendarGrid.evaluate((node) => node.scrollWidth);
  const firstDayWidth = await firstDayColumn.evaluate((node) => node.getBoundingClientRect().width);

  expect(gridWidth).toBeGreaterThan(390);
  expect(firstDayWidth).toBeGreaterThanOrEqual(180);
});

test("app boots with the persisted ui language from settings", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "en-US" },
  });

  try {
    await page.goto("/calendar");
    await expect(page.getByRole("link", { name: "Calendar" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Settings" })).toBeVisible();
    await expect(page.getByText("Mon").first()).toBeVisible();
    await expect(page.getByRole("link", { name: "日历" })).toHaveCount(0);
  } finally {
    await request.patch(`${API_BASE}/settings/language.ui_language`, {
      data: { value_json: "zh-CN" },
    });
  }
});

test("preference chat uses localized labels and shows formatted rule kinds", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });

  await page.goto("/preference-chat");
  await expect(page.getByRole("heading", { name: "偏好对话" })).toBeVisible();
  await expect(page.getByText("偏好内容")).toBeVisible();
  await expect(page.getByRole("button", { name: "发送" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "规则草稿" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "生效规则" })).toBeVisible();

  await page.getByRole("textbox").fill("上午 9 到 11 点留给 deep work。");
  await page.getByRole("button", { name: "发送" }).click();

  await expect(page.getByText("保留上午专注时段").first()).toBeVisible();
  await expect(page.getByText("精力时间窗").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "确认" }).first()).toBeVisible();
});

test("manual capture reaches inbox and confirms into calendar", async ({ page }) => {
  const messageTitle = "Jeff smoke task";
  await page.goto("/calendar");
  await page.getByRole("button", { name: "捕获" }).click();
  const captureOverlay = page.locator(".overlay-card").filter({ hasText: "原始文本" }).first();
  await expect(captureOverlay).toContainText("原始文本");
  await expect(captureOverlay).toContainText("来源标签");
  await captureOverlay.locator("textarea").fill(`${messageTitle} 请周五前完成，预计需要一小时。`);
  await captureOverlay.getByRole("button", { name: "捕获" }).click();

  await page.waitForURL("**/inbox");
  const draftButton = page.locator("button").filter({ hasText: messageTitle }).first();
  await expect(draftButton).toBeVisible();
  await draftButton.click();
  await page.getByRole("button", { name: "确认并安排" }).click();
  const scheduleOverlay = page.locator(".overlay-card").filter({ hasText: "安排日程" }).first();
  await expect(scheduleOverlay).toContainText("安排在工作时间内");
  await expect(scheduleOverlay).not.toContainText("within_working_hours");
  await page.locator(".action-panel").first().click();

  await page.goto("/calendar");
  await expect(page.locator(".block-schedule").filter({ hasText: messageTitle }).first()).toBeVisible();
});

test("confirm and schedule shows a clear message when no feasible slot exists", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  await request.patch(`${API_BASE}/settings/calendar.working_hours`, {
    data: {
      value_json: {
        timezone: "local",
        days: [0, 1, 2, 3, 4, 5, 6],
        start: "09:00",
        end: "10:00",
      },
    },
  });

  try {
    await page.goto("/calendar");
    await page.getByRole("button", { name: "捕获" }).click();
    await page
      .locator(".overlay-card textarea")
      .fill("Please prepare the board memo by Friday. It needs two uninterrupted hours.");
    await page.locator(".overlay-card").getByRole("button", { name: "捕获" }).click();

    await page.waitForURL("**/inbox");
    const draftButton = page
      .locator("button")
      .filter({ hasText: "Please prepare the board memo" })
      .first();
    await expect(draftButton).toBeVisible();
    await draftButton.click();
    await page.getByLabel("时长（分钟）").fill("120");
    await page.getByRole("button", { name: "确认并安排" }).click();

    const scheduleOverlay = page.locator(".overlay-card").filter({ hasText: "安排日程" }).first();
    await expect(scheduleOverlay).toContainText("无法安排：任务时长超过当前配置的工作时间窗口。");
    await expect(scheduleOverlay).not.toContainText("configured working-hours window");
  } finally {
    await request.patch(`${API_BASE}/settings/calendar.working_hours`, {
      data: {
        value_json: {
          timezone: "local",
          days: [0, 1, 2, 3, 4],
          start: "09:00",
          end: "18:00",
        },
      },
    });
  }
});

test("settings tooltip and locale persistence work", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });

  try {
    await page.goto("/calendar");
    await page.getByRole("button", { name: "设置" }).click();
    const settingsDrawer = page.locator(".drawer").filter({ hasText: "设置" }).first();
    await expect(settingsDrawer.getByText("language.ui_language")).toHaveCount(0);
    await expect(settingsDrawer).toContainText(
      "手动捕获或已连接来源进入系统后，是否自动调用分析流程生成 WorkItemDraft。",
    );
    await page.getByRole("button", { name: "自动生成草稿" }).click();
    await expect(page.locator(".tooltip-card")).toContainText(
      "手动捕获或已连接来源进入系统后，是否自动调用分析流程生成 WorkItemDraft。",
    );
    await expect(settingsDrawer.getByText("Agent 输出语言", { exact: true })).toBeVisible();
    await expect(settingsDrawer.getByText("Vault 路径", { exact: true })).toBeVisible();

    const agentLanguageRow = settingsDrawer.locator(".setting-row").filter({ hasText: "Agent 输出语言" }).first();
    await agentLanguageRow.getByRole("button", { name: "查看手册说明" }).click();
    const manualDrawer = page.locator(".drawer-manual");
    await expect(manualDrawer).toContainText("Agent 输出语言策略");
    await expect(manualDrawer).toContainText("language.agent_output_language");
    await manualDrawer.getByRole("button", { name: "取消" }).click();

    await page.locator(".drawer select").first().selectOption("en-US");
    await expect(page.getByRole("link", { name: "Calendar" })).toBeVisible();

    await page.reload();
    await expect(page.getByRole("link", { name: "Calendar" })).toBeVisible();
    await page.getByRole("button", { name: "Settings" }).click();
    await expect(page.getByText("Vault Path")).toBeVisible();
    const englishDrawer = page.locator(".drawer").filter({ hasText: "Settings" }).first();
    await expect(englishDrawer.getByText("language.ui_language")).toHaveCount(0);
    await page.getByRole("button", { name: "Auto Generate Drafts" }).click();
    await expect(page.locator(".tooltip-card")).toContainText(
      "Whether captured inputs automatically run through the analysis pipeline to create a WorkItemDraft.",
    );
  } finally {
    await request.patch(`${API_BASE}/settings/language.ui_language`, {
      data: { value_json: "zh-CN" },
    });
  }
});

test("settings drawer data sync actions create and list local backups", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });

  await page.goto("/calendar");
  await page.getByRole("button", { name: "设置" }).click();

  const drawer = page.locator(".drawer").filter({ hasText: "设置" }).first();
  await expect(drawer).toContainText("数据与同步");
  await expect(drawer).toContainText("Vault 路径");
  await expect(drawer).toContainText("OAuth token");

  await drawer.getByRole("button", { name: "创建本地备份" }).click();
  await expect(drawer).toContainText("本地备份已创建。");
  await expect(drawer).toContainText("taskos-backup-");

  await drawer.getByRole("button", { name: "导出快照" }).click();
  await expect(drawer).toContainText("数据快照已导出到浏览器下载。");
});



test("manual book search resolves publish guidance by intent", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });

  await page.goto("/calendar");
  await page.getByRole("button", { name: "打开手册" }).click();

  const manualDrawer = page.locator(".drawer-manual");
  await expect(manualDrawer).toContainText("使用手册");
  await manualDrawer.getByLabel("搜索手册").fill("Confirm & Schedule 后直接发布到 Google Calendar");
  await manualDrawer.getByRole("button", { name: "发布到 Google Calendar" }).click();

  await expect(manualDrawer).toContainText("automation.ask_before_calendar_publish");
  await expect(manualDrawer).toContainText("Confirm & Schedule 后直接发布到 Google Calendar");
  await manualDrawer.getByRole("button", { name: "确认并安排后自动发布" }).click();
  await expect(manualDrawer).toContainText(
    "真实 Google Calendar OAuth 会触发真实外部发布；local stub 连接则只记录本地占位状态。",
  );
});


test("control center source detail panel manages placeholder gmail connection", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  await request.patch(`${API_BASE}/settings/sources.gmail.personal.auth_state`, {
    data: { value_json: "disconnected" },
  });
  await request.patch(`${API_BASE}/settings/sources.gmail.personal.account_email`, {
    data: { value_json: "" },
  });
  await request.patch(`${API_BASE}/settings/sources.gmail.personal.include_labels`, {
    data: { value_json: ["INBOX"] },
  });

  try {
    await page.goto("/control-center");
    const gmailCard = page.locator(".source-card").filter({ hasText: "Gmail" }).first();
    await gmailCard.getByRole("button", { name: "管理" }).click();
    const detail = page.locator(".source-detail-panel");
    await expect(detail).toContainText("未连接");
    await detail.getByRole("button", { name: "使用本地占位" }).click();
    await expect(detail).toContainText("已连接（本地占位）");
    await expect(detail).toContainText("local-placeholder@gmail.local");
    await expect(detail).toContainText("用于可重复测试和离线演练");
    await expect(detail).toContainText("不会访问真实外部数据");
    await expect(detail).not.toContainText("sources.gmail.personal.include_labels");
    await expect(detail).not.toContainText("gmail:personal.polling_interval_min");

    const includeLabelsRow = detail.locator(".setting-row").filter({ hasText: "包含标签" }).first();
    await includeLabelsRow.getByRole("textbox", { name: "包含标签" }).fill("INBOX, STARRED");
    await includeLabelsRow.getByRole("button", { name: "保存" }).click();

    await expect
      .poll(async () => {
        const includeLabelsResponse = await request.get(
          `${API_BASE}/settings/sources.gmail.personal.include_labels`,
        );
        return (await includeLabelsResponse.json()).value_json;
      })
      .toEqual(["INBOX", "STARRED"]);

    await detail.getByRole("button", { name: "断开连接" }).click();
    await expect(detail).toContainText("未连接");
  } finally {
    await request.post(`${API_BASE}/connectors/gmail/disconnect`);
    await request.patch(`${API_BASE}/settings/sources.gmail.personal.include_labels`, {
      data: { value_json: ["INBOX"] },
    });
  }
});

test("control center gmail oauth panel starts localhost auth session", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  await request.post(`${API_BASE}/connectors/gmail/disconnect`);
  await request.patch(`${API_BASE}/settings/sources.gmail.personal.oauth_client_id`, {
    data: { value_json: "" },
  });

  try {
    await page.goto("/control-center");
    const gmailCard = page.locator(".source-card").filter({ hasText: "Gmail" }).first();
    await gmailCard.getByRole("button", { name: "管理" }).click();

    const detail = page.locator(".source-detail-panel");
    await expect(detail).toContainText("真实 Gmail OAuth");

    const oauthPanel = detail.locator(".gmail-oauth-card");
    await oauthPanel.getByRole("textbox", { name: "OAuth 客户端 ID" }).fill("gmail-client-id");
    await oauthPanel.getByRole("button", { name: "开始 OAuth" }).click();

    await expect(oauthPanel).toContainText("等待浏览器登录");
    await expect(oauthPanel.getByRole("link", { name: "打开 Google 登录" })).toHaveAttribute(
      "href",
      /accounts\.google\.com/,
    );

    const oauthClientIdResponse = await request.get(
      `${API_BASE}/settings/sources.gmail.personal.oauth_client_id`,
    );
    expect((await oauthClientIdResponse.json()).value_json).toBe("gmail-client-id");
  } finally {
    await request.post(`${API_BASE}/connectors/gmail/disconnect`);
    await request.patch(`${API_BASE}/settings/sources.gmail.personal.oauth_client_id`, {
      data: { value_json: "" },
    });
  }
});

test("control center google calendar oauth panel starts localhost auth session", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  await request.post(`${API_BASE}/connectors/google-calendar/disconnect`);
  await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.oauth_client_id`, {
    data: { value_json: "" },
  });

  try {
    await page.goto("/control-center");
    const calendarCard = page.locator(".source-card").filter({ hasText: "Google Calendar" }).first();
    await calendarCard.getByRole("button", { name: "管理" }).click();

    const detail = page.locator(".source-detail-panel");
    await expect(detail).toContainText("真实 Google Calendar OAuth");

    const oauthPanel = detail.locator(".google-calendar-oauth-card");
    await oauthPanel.getByRole("textbox", { name: "OAuth 客户端 ID" }).fill("gcal-client-id");
    await oauthPanel.getByRole("button", { name: "开始 OAuth" }).click();

    await expect(oauthPanel).toContainText("等待浏览器登录");
    await expect(oauthPanel.getByRole("link", { name: "打开 Google 登录" })).toHaveAttribute(
      "href",
      /accounts\.google\.com/,
    );

    const oauthClientIdResponse = await request.get(
      `${API_BASE}/settings/sources.google_calendar.primary.oauth_client_id`,
    );
    expect((await oauthClientIdResponse.json()).value_json).toBe("gcal-client-id");
  } finally {
    await request.post(`${API_BASE}/connectors/google-calendar/disconnect`);
    await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.oauth_client_id`, {
      data: { value_json: "" },
    });
  }
});

test("google calendar source detail uses available calendars for selection", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.auth_state`, {
    data: { value_json: "oauth_connected" },
  });
  await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.account_email`, {
    data: { value_json: "owner@example.com" },
  });
  await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.available_calendars`, {
    data: {
      value_json: [
        { id: "owner@example.com", summary: "Owner", primary: true },
        { id: "alpha", summary: "Alpha", primary: false },
        { id: "team@group.calendar.google.com", summary: "Team", primary: false },
      ],
    },
  });
  await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.read_calendars`, {
    data: { value_json: ["alpha"] },
  });
  await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.default_write_calendar`, {
    data: { value_json: "team@group.calendar.google.com" },
  });

  try {
    await page.goto("/control-center");
    const calendarCard = page.locator(".source-card").filter({ hasText: "Google Calendar" }).first();
    await calendarCard.getByRole("button", { name: "管理" }).click();

    const detail = page.locator(".source-detail-panel");
    const readCalendarsRow = detail.locator(".setting-row").filter({ hasText: "读取哪些日历" }).first();
    await expect(readCalendarsRow.getByRole("checkbox", { name: /Alpha/ })).toBeChecked();
    await readCalendarsRow.getByRole("checkbox", { name: /Team/ }).check();

    await expect
      .poll(async () => {
        const readCalendarsResponse = await request.get(
          `${API_BASE}/settings/sources.google_calendar.primary.read_calendars`,
        );
        return (await readCalendarsResponse.json()).value_json;
      })
      .toEqual(["alpha", "team@group.calendar.google.com"]);

    await detail.getByRole("combobox", { name: "默认写入日历" }).selectOption("owner@example.com");

    await expect
      .poll(async () => {
        const defaultWriteResponse = await request.get(
          `${API_BASE}/settings/sources.google_calendar.primary.default_write_calendar`,
        );
        return (await defaultWriteResponse.json()).value_json;
      })
      .toBe("owner@example.com");
  } finally {
    await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.available_calendars`, {
      data: { value_json: [] },
    });
    await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.read_calendars`, {
      data: { value_json: [] },
    });
    await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.default_write_calendar`, {
      data: { value_json: "primary" },
    });
    await request.post(`${API_BASE}/connectors/google-calendar/disconnect`);
  }
});

test("control center connector instances expose enable and sync status", async ({ page, request }) => {
  await request.patch(`${API_BASE}/connectors/instances/gmail:personal`, {
    data: { enabled: false },
  });

  try {
    await page.goto("/control-center");
    const gmailCard = page.locator(".source-card").filter({ hasText: "Gmail" }).first();
    await expect(gmailCard).toContainText("捕获方式");
    await expect(gmailCard).toContainText("轮询拉取");
    const enabledToggle = gmailCard.getByRole("checkbox");
    await enabledToggle.click();
    await expect(enabledToggle).toBeChecked();
    await gmailCard.getByRole("button", { name: "立即同步" }).click();
    await expect(gmailCard).toContainText("OAuth 连接尚未配置。");
    await expect(gmailCard).toContainText("邮件");
    await expect(gmailCard).toContainText("错误");
  } finally {
    await request.patch(`${API_BASE}/connectors/instances/gmail:personal`, {
      data: { enabled: false },
    });
  }
});

test("gmail sync imports a review draft into inbox when source auto drafts are on", async ({ page, request }) => {
  const label = `vip_${Date.now() % 100000}`;
  const labelDisplay = label
    .split(/[_-]/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
  const expectedTitle = `Reply to ${labelDisplay} vendor renewal`;

  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  await request.patch(`${API_BASE}/settings/sources.gmail.personal.include_labels`, {
    data: { value_json: [label] },
  });
  await request.patch(`${API_BASE}/settings/sources.gmail.personal.fetch_thread_context`, {
    data: { value_json: true },
  });
  await request.patch(`${API_BASE}/settings/sources.gmail.personal.auto_generate_drafts`, {
    data: { value_json: true },
  });
  await request.post(`${API_BASE}/connectors/gmail/connect`);

  try {
    await page.goto("/control-center");
    const gmailCard = page.locator(".source-card").filter({ hasText: "Gmail" }).first();
    await gmailCard.getByRole("button", { name: "立即同步" }).click();

    await expect
      .poll(async () => {
        const response = await request.get(`${API_BASE}/drafts?status=pending_review`);
        const drafts = await response.json();
        return drafts.some((draft: { title: { value: string } }) => draft.title.value === expectedTitle);
      })
      .toBeTruthy();

    await page.goto("/inbox");
    const draftButton = page.locator("button").filter({ hasText: expectedTitle }).first();
    await expect(draftButton).toBeVisible();
    await draftButton.click();
    await expect(page.locator(".drawer-section").filter({ hasText: "来源标签" }).first()).toContainText(
      `Gmail / Client ${labelDisplay} / ${labelDisplay} vendor renewal`,
    );
    await expect(page.locator(".source-snapshot").first()).toContainText("vendor renewal summary");
  } finally {
    try {
      await request.post(`${API_BASE}/connectors/gmail/disconnect`);
      await request.patch(`${API_BASE}/settings/sources.gmail.personal.include_labels`, {
        data: { value_json: ["INBOX"] },
      });
      await request.patch(`${API_BASE}/settings/sources.gmail.personal.fetch_thread_context`, {
        data: { value_json: true },
      });
      await request.patch(`${API_BASE}/settings/sources.gmail.personal.auto_generate_drafts`, {
        data: { value_json: true },
      });
    } catch {}
  }
});

test("google calendar sync imports a locked event into calendar when auto import is on", async ({ page, request }) => {
  const calendarId = `Alpha${Date.now() % 100000}`;
  const expectedTitle = `${calendarId} sync review`;

  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  await request.patch(`${API_BASE}/settings/calendar.auto_import_calendar_items`, {
    data: { value_json: true },
  });
  await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.read_calendars`, {
    data: { value_json: [calendarId] },
  });
  await request.post(`${API_BASE}/connectors/google-calendar/connect`);

  try {
    await page.goto("/control-center");
    const calendarCard = page.locator(".source-card").filter({ hasText: "Google Calendar" }).first();
    await calendarCard.getByRole("button", { name: "立即同步" }).click();

    await expect
      .poll(async () => {
        const response = await request.get(`${API_BASE}/work-items`);
        const items = await response.json();
        return items.some((item: { title: string; kind: string; locked: boolean }) => item.title === expectedTitle && item.kind === "event" && item.locked);
      })
      .toBeTruthy();

    await page.goto("/calendar");
    const eventButton = page.getByRole("button", { name: expectedTitle }).first();
    await expect(eventButton).toBeVisible();
    await eventButton.click();
    const drawer = page.locator(".drawer-detail");
    await expect(drawer).toContainText("已锁定");
    await expect(drawer).toContainText(expectedTitle);
  } finally {
    try {
      await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.read_calendars`, {
        data: { value_json: ["primary"] },
      });
      await request.patch(`${API_BASE}/settings/calendar.auto_import_calendar_items`, {
        data: { value_json: true },
      });
      await request.post(`${API_BASE}/connectors/google-calendar/disconnect`);
    } catch {}
  }
});


test("google calendar sync sends imported events to inbox when auto import is off", async ({ page, request }) => {
  const calendarId = `Beta${Date.now() % 100000}`;
  const expectedTitle = `${calendarId} sync review`;

  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  await request.patch(`${API_BASE}/settings/calendar.auto_import_calendar_items`, {
    data: { value_json: false },
  });
  await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.read_calendars`, {
    data: { value_json: [calendarId] },
  });
  await request.post(`${API_BASE}/connectors/google-calendar/connect`);

  try {
    await page.goto("/control-center");
    const calendarCard = page.locator(".source-card").filter({ hasText: "Google Calendar" }).first();
    await calendarCard.getByRole("button", { name: "立即同步" }).click();

    await expect
      .poll(async () => {
        const response = await request.get(`${API_BASE}/drafts?status=pending_review`);
        const drafts = await response.json();
        return drafts.some((draft: { title: { value: string } }) => draft.title.value === expectedTitle);
      })
      .toBeTruthy();

    await page.goto("/inbox");
    const draftButton = page.locator("button").filter({ hasText: expectedTitle }).first();
    await expect(draftButton).toBeVisible();
    await draftButton.click();
    await expect(page.locator(".drawer-section").filter({ hasText: "来源标签" }).first()).toContainText(`Google Calendar / ${calendarId}`);
    await expect(page.locator(".source-snapshot").first()).toContainText("imported from Google Calendar");
  } finally {
    try {
      await request.patch(`${API_BASE}/settings/sources.google_calendar.primary.read_calendars`, {
        data: { value_json: ["primary"] },
      });
      await request.patch(`${API_BASE}/settings/calendar.auto_import_calendar_items`, {
        data: { value_json: true },
      });
      await request.post(`${API_BASE}/connectors/google-calendar/disconnect`);
    } catch {}
  }
});


test("inbox review surface shows source evidence and persists priority edits", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });

  const inputResponse = await request.post(`${API_BASE}/inputs/manual`, {
    data: {
      raw_text: "Please prepare the vendor renewal summary before Friday afternoon.",
      source_label: "Playwright Review",
      language: "en-US",
    },
  });
  const input = await inputResponse.json();
  const draftResponse = await request.post(`${API_BASE}/inputs/${input.input_id}/analyze`);
  const draft = await draftResponse.json();

  await page.goto("/inbox");
  await page.getByRole("button", { name: /Please prepare the vendor renewal summary/ }).first().click();
  await expect(page.locator(".drawer-section").filter({ hasText: "来源标签" }).first()).toContainText("Playwright Review");
  await expect(page.locator(".source-snapshot").first()).toContainText("Please prepare the vendor renewal summary before Friday afternoon.");
  await expect(page.getByText("证据")).toBeVisible();

  await page.getByLabel("优先级").fill("88");
  await page.getByRole("button", { name: "保存" }).click();

  await expect
    .poll(async () => {
      const updatedDraftResponse = await request.get(`${API_BASE}/drafts/${draft.draft_id}`);
      const updatedDraft = await updatedDraftResponse.json();
      return updatedDraft.priority.adjusted_score;
    })
    .toBe(88);
});


test("work item drawer shows source snapshot and schedule block can open parent task", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });

  const inputResponse = await request.post(`${API_BASE}/inputs/manual`, {
    data: {
      raw_text: "Please finalize the quarterly budget before Friday noon.",
      source_label: "Playwright Drawer",
      language: "en-US",
    },
  });
  const input = await inputResponse.json();
  const draftResponse = await request.post(`${API_BASE}/inputs/${input.input_id}/analyze`);
  const draft = await draftResponse.json();
  const confirmResponse = await request.post(`${API_BASE}/drafts/${draft.draft_id}/confirm`, {
    data: { kind: "task", title: "Quarterly budget", estimated_duration_min: 60 },
  });
  const workItem = await confirmResponse.json();
  const optionsResponse = await request.post(`${API_BASE}/work-items/${workItem.id}/schedule-options`);
  const options = await optionsResponse.json();
  await request.post(`${API_BASE}/work-items/${workItem.id}/schedule`, {
    data: options[0],
  });

  await page.goto(`/calendar?workItemId=${workItem.id}`);
  const drawer = page.locator(".drawer-detail");
  await expect(drawer).toContainText("原始文本");
  await expect(drawer).toContainText("Please finalize the quarterly budget before Friday noon.");
  await expect(drawer).toContainText("约束");

  await page.goto("/calendar");
  await page.locator(".block-schedule").filter({ hasText: "Quarterly budget" }).first().click();
  await expect(drawer).toContainText("安排原因");
  await expect(drawer).toContainText("安排在工作时间内");
  await expect(drawer).not.toContainText("within_working_hours");
  await drawer.getByRole("button", { name: "打开父任务" }).click();
  await expect(drawer).toContainText("安排日程");
});



test("inbox can open a captured input directly by query param", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  const inputResponse = await request.post(`${API_BASE}/inputs/manual`, {
    data: {
      raw_text: "Please review the vendor contract before Thursday.",
      source_label: "Playwright Input Preview",
      language: "en-US",
    },
  });
  const input = await inputResponse.json();

  await page.goto(`/inbox?inputId=${input.input_id}`);
  await expect(page.getByText("已捕获输入")).toBeVisible();
  await expect(page.getByText("Please review the vendor contract before Thursday.")).toBeVisible();
  await expect(page.getByRole("button", { name: "分析" })).toBeVisible();
});


test("logs drawer filters connector errors and opens related items", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/language.ui_language`, {
    data: { value_json: "zh-CN" },
  });
  const inputResponse = await request.post(`${API_BASE}/inputs/manual`, {
    data: {
      raw_text: "Prepare the launch checklist by Friday.",
      source_label: "Playwright Logs",
      language: "en-US",
    },
  });
  const input = await inputResponse.json();
  const draftResponse = await request.post(`${API_BASE}/inputs/${input.input_id}/analyze`);
  const draft = await draftResponse.json();
  const confirmResponse = await request.post(`${API_BASE}/drafts/${draft.draft_id}/confirm`, {
    data: { kind: "task", title: "Launch checklist", estimated_duration_min: 60 },
  });
  const workItem = await confirmResponse.json();

  await request.patch(`${API_BASE}/connectors/instances/gmail:personal`, {
    data: { enabled: true, polling_interval_min: 10 },
  });

  try {
    await request.post(`${API_BASE}/connectors/instances/gmail:personal/sync-now`);

    await page.goto("/calendar");
    await page.getByRole("button", { name: "日志" }).click();
    await page.getByLabel("来源连接器").selectOption("gmail");
    await expect(page.locator(".drawer-wide")).toContainText("来源同步失败");
    await expect(page.locator(".drawer-wide")).not.toContainText("connector_polling_failed");

    await page.getByLabel("来源连接器").selectOption("");
    await page.getByLabel("关联对象 ID").fill(workItem.id);
    await expect(page.locator(".drawer-wide")).toContainText("草稿已确认");
    await expect(page.locator(".drawer-wide")).not.toContainText("draft_confirmed");

    await page.getByRole("button", { name: "打开事项" }).first().click();
    await expect(page).toHaveURL(new RegExp(`/calendar\\?workItemId=${workItem.id}`));
    await expect(page.locator(".drawer-right")).toContainText("Launch checklist");
    await expect(page.getByRole("button", { name: "导出调试包" })).toHaveCount(0);
  } finally {
    await request.patch(`${API_BASE}/connectors/instances/gmail:personal`, {
      data: { enabled: false },
    });
  }
});


test("control center models surface manual stage settings and ollama health", async ({ page, request }) => {
  await request.patch(`${API_BASE}/settings/models.active_preset`, {
    data: { value_json: "manual" },
  });
  await request.patch(`${API_BASE}/settings/models.provider_backend`, {
    data: { value_json: "ollama" },
  });

  try {
    await page.goto("/control-center");
    await page.getByRole("button", { name: "模型" }).click();
    await expect(page.getByText("手动阶段模型")).toBeVisible();
    await expect(page.locator(".model-stage-grid").getByText("工作项抽取")).toBeVisible();
    await expect(page.locator(".source-card").filter({ hasText: "实际路由" }).first()).not.toContainText("candidate_detection");
    await page.getByRole("button", { name: "检查连接" }).click();
    const ollamaCard = page.locator(".source-card").filter({ hasText: "Ollama 状态" }).first();
    await expect(ollamaCard).toContainText("不可用");
    await expect(ollamaCard).toContainText("无法连接到 Ollama：");
    await expect(ollamaCard).toContainText("http://127.0.0.1:11434");
  } finally {
    await request.patch(`${API_BASE}/settings/models.provider_backend`, {
      data: { value_json: "mock" },
    });
    await request.patch(`${API_BASE}/settings/models.active_preset`, {
      data: { value_json: "local_cheap" },
    });
  }
});
