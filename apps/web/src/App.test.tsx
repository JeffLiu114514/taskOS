import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import App from "./App";
import { I18nProvider } from "./i18n";

describe("App", () => {
  it("renders the shell navigation", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <I18nProvider>
          <MemoryRouter initialEntries={["/calendar"]}>
            <App />
          </MemoryRouter>
        </I18nProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByText("TaskOS")).toBeTruthy();
  });

  it("opens settings and logs from desktop bridge events", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <I18nProvider>
          <MemoryRouter initialEntries={["/calendar"]}>
            <App />
          </MemoryRouter>
        </I18nProvider>
      </QueryClientProvider>,
    );

    fireEvent(window, new Event("taskos:open-settings"));
    expect(screen.getAllByText("设置").length).toBeGreaterThan(1);

    fireEvent(window, new Event("taskos:open-logs"));
    expect(screen.getAllByText("日志").length).toBeGreaterThan(1);
  });
});
