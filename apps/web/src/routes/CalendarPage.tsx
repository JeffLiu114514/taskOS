import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ConfirmedWorkItem, ScheduleBlock } from "@taskos/shared-schemas";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { formatMonthDayForLocale, formatWeekdayForLocale } from "../i18n/format";
import { WorkItemDrawer } from "../components/work-item/WorkItemDrawer";
import { useI18n } from "../i18n";

type SelectedState =
  | { kind: "work-item"; item: ConfirmedWorkItem }
  | { kind: "schedule-block"; block: ScheduleBlock; parent?: ConfirmedWorkItem }
  | null;

const START_HOUR = 8;
const END_HOUR = 20;
const TIMELINE_HEIGHT = 640;

function startOfWeek(date: Date) {
  const copy = new Date(date);
  const day = copy.getDay();
  const diff = (day === 0 ? -6 : 1) - day;
  copy.setDate(copy.getDate() + diff);
  copy.setHours(0, 0, 0, 0);
  return copy;
}

export function CalendarPage() {
  const { locale, t } = useI18n();
  const [selected, setSelected] = useState<SelectedState>(null);
  const [searchParams, setSearchParams] = useSearchParams();
  const workItemsQuery = useQuery({ queryKey: ["work-items"], queryFn: api.getWorkItems });
  const scheduleBlocksQuery = useQuery({ queryKey: ["schedule-blocks"], queryFn: api.getScheduleBlocks });

  const focusedWorkItemId = searchParams.get("workItemId");
  const focusedScheduleBlockId = searchParams.get("scheduleBlockId");

  const week = useMemo(() => {
    const start = startOfWeek(new Date());
    return Array.from({ length: 7 }, (_, index) => {
      const date = new Date(start);
      date.setDate(start.getDate() + index);
      return date;
    });
  }, []);

  const workItems = workItemsQuery.data ?? [];
  const scheduleBlocks = scheduleBlocksQuery.data ?? [];
  const isLoading = workItemsQuery.isPending || scheduleBlocksQuery.isPending;

  useEffect(() => {
    if (focusedScheduleBlockId) {
      const block = scheduleBlocks.find((item) => item.id === focusedScheduleBlockId);
      if (block && (selected?.kind !== "schedule-block" || selected.block.id !== block.id)) {
        const parent = workItems.find((item) => item.id === block.work_item_id);
        setSelected({ kind: "schedule-block", block, parent });
      }
      return;
    }

    if (focusedWorkItemId) {
      const item = workItems.find((candidate) => candidate.id === focusedWorkItemId);
      if (item && (selected?.kind !== "work-item" || selected.item.id !== item.id)) {
        setSelected({ kind: "work-item", item });
      }
    }
  }, [focusedScheduleBlockId, focusedWorkItemId, scheduleBlocks, selected, workItems]);

  const unscheduledTasks = workItems.filter(
    (item) => item.kind === "task" && !item.deadline_at && item.status !== "scheduled",
  );

  return (
    <>
      <div className="calendar-layout">
        <aside className="unscheduled-rail">
          <div className="section-header">
            <h3>{t("calendar.unscheduled")}</h3>
          </div>
          <div className="stack">
            {isLoading ? <p className="muted-text">{t("calendar.loading")}</p> : null}
            {!isLoading && unscheduledTasks.length === 0 ? <p className="muted-text">{t("calendar.noUnscheduled")}</p> : null}
            {unscheduledTasks.map((item) => (
              <button
                key={item.id}
                type="button"
                className="panel small-card"
                onClick={() => setSelected({ kind: "work-item", item })}
              >
                <strong>{item.title}</strong>
                <span>{item.estimated_duration_min ?? 60} min</span>
              </button>
            ))}
          </div>
        </aside>
        <main className="calendar-main">
          <div className="calendar-grid">
            {week.map((day) => {
              const key = day.toISOString().slice(0, 10);
              const dayTasks = workItems.filter(
                (item) =>
                  item.kind === "task" &&
                  item.deadline_at &&
                  new Date(item.deadline_at).toISOString().slice(0, 10) === key,
              );
              const dayEvents = workItems.filter(
                (item) =>
                  item.kind === "event" &&
                  item.start_at &&
                  new Date(item.start_at).toISOString().slice(0, 10) === key,
              );
              const dayBlocks = scheduleBlocks.filter(
                (block) => new Date(block.start_at).toISOString().slice(0, 10) === key,
              );
              return (
                <section key={key} className="day-column">
                  <header className="day-header">
                    <strong>{formatWeekdayForLocale(locale, day)}</strong>
                    <span>{formatMonthDayForLocale(locale, day)}</span>
                  </header>
                  <div className="task-lane">
                    <div className="lane-title">{t("calendar.taskLane")}</div>
                    <div className="stack">
                      {!isLoading && dayTasks.length === 0 ? <span className="muted-text">{t("calendar.emptyLane")}</span> : null}
                      {dayTasks.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          className="chip chip-task"
                          onClick={() => setSelected({ kind: "work-item", item })}
                        >
                          {item.title}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="timeline">
                    <div className="timeline-background">
                      {Array.from({ length: END_HOUR - START_HOUR + 1 }, (_, index) => (
                        <div key={index} className="time-row">
                          <span>{`${START_HOUR + index}:00`}</span>
                        </div>
                      ))}
                    </div>
                    {dayEvents.map((item) => {
                      const startAt = item.start_at!;
                      const endAt = item.end_at ?? startAt;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          className="calendar-block block-event"
                          style={blockStyle(startAt, endAt)}
                          onClick={() => setSelected({ kind: "work-item", item })}
                        >
                          <strong>{item.title}</strong>
                        </button>
                      );
                    })}
                    {dayBlocks.map((block) => {
                      const parent = workItems.find((item) => item.id === block.work_item_id);
                      return (
                        <button
                          key={block.id}
                          type="button"
                          className="calendar-block block-schedule"
                          style={blockStyle(block.start_at, block.end_at)}
                          onClick={() => setSelected({ kind: "schedule-block", block, parent })}
                        >
                          <strong>{block.title}</strong>
                        </button>
                      );
                    })}
                  </div>
                </section>
              );
            })}
          </div>
        </main>
      </div>
      <WorkItemDrawer selected={selected} onClose={closeSelected} />
    </>
  );

  function closeSelected() {
    setSelected(null);
    if (!focusedWorkItemId && !focusedScheduleBlockId) {
      return;
    }
    const next = new URLSearchParams(searchParams);
    next.delete("workItemId");
    next.delete("scheduleBlockId");
    setSearchParams(next, { replace: true });
  }
}

function blockStyle(startAt: string, endAt: string) {
  const start = new Date(startAt);
  const end = new Date(endAt);
  const startMinutes = (start.getHours() - START_HOUR) * 60 + start.getMinutes();
  const endMinutes = (end.getHours() - START_HOUR) * 60 + end.getMinutes();
  const totalMinutes = (END_HOUR - START_HOUR) * 60;
  return {
    top: `${Math.max(0, (startMinutes / totalMinutes) * TIMELINE_HEIGHT)}px`,
    height: `${Math.max(48, ((endMinutes - startMinutes) / totalMinutes) * TIMELINE_HEIGHT)}px`,
  };
}
