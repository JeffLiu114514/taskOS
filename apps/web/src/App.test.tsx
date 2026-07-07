import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import App from "./App";
import { I18nProvider } from "./i18n";
import enUS from "./i18n/locales/en-US.json";
import zhCN from "./i18n/locales/zh-CN.json";
import { formatReasonCodeLabel } from "./i18n/reasonCodes";

describe("App", () => {
  it("renders the shell navigation", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <I18nProvider>
          <MemoryRouter initialEntries={["/calendar"]}>
            <App />
          </MemoryRouter>
        </I18nProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("TaskOS")).toBeTruthy();
  });

  it("opens settings and logs from desktop bridge events", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <I18nProvider>
          <MemoryRouter initialEntries={["/calendar"]}>
            <App />
          </MemoryRouter>
        </I18nProvider>
      </QueryClientProvider>,
    );

    await screen.findByText("TaskOS");
    fireEvent(window, new Event("taskos:open-settings"));
    expect(screen.getAllByText("设置").length).toBeGreaterThan(1);

    fireEvent(window, new Event("taskos:open-logs"));
    expect(screen.getAllByText("日志").length).toBeGreaterThan(1);
  });

  it("keeps live-vs-stub calendar copy aligned with the implemented v0.1 behavior", () => {
    expect(enUS.controlCenter.localStubConnectedNote).toContain("repeatable testing");
    expect(enUS.controlCenter.localStubConnectedNote).not.toContain("Real OAuth is still pending");
    expect(enUS.workItem.publishDialogBody).toContain("No external Google Calendar event will be created");
    expect(enUS.workItem.publishDialogBody).not.toContain("Real external calendar writes are still pending");

    expect(zhCN.controlCenter.localStubConnectedNote).toContain("可重复测试和离线演练");
    expect(zhCN.controlCenter.localStubConnectedNote).not.toContain("真实 OAuth 仍未接入");
    expect(zhCN.workItem.publishDialogBody).toContain("不会创建真实的 Google Calendar 事件");
    expect(zhCN.workItem.publishDialogBody).not.toContain("真实的外部日历写入仍未完成");
  });

  it("formats reason codes into user-facing labels", () => {
    const resolve = (dict: Record<string, unknown>, key: string) =>
      key.split(".").reduce<unknown>((current, segment) => {
        if (current && typeof current === "object") {
          return (current as Record<string, unknown>)[segment];
        }
        return undefined;
      }, dict);

    expect(
      formatReasonCodeLabel((key) => String(resolve(enUS as Record<string, unknown>, key) ?? key), "within_working_hours"),
    ).toBe("Within working hours");
    expect(
      formatReasonCodeLabel((key) => String(resolve(zhCN as Record<string, unknown>, key) ?? key), "no_conflict"),
    ).toBe("与现有日程不冲突");
    expect(
      formatReasonCodeLabel((key) => String(resolve(enUS as Record<string, unknown>, key) ?? key), "custom_reason_code"),
    ).toBe("Custom Reason Code");
  });
});
