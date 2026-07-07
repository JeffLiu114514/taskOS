import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { CanonicalInput, WorkItemDraft } from "@taskos/shared-schemas";
import { useSearchParams } from "react-router-dom";
import { getApiErrorMessage } from "../api/errors";
import { APIError, api, type ScheduleOption } from "../api/client";
import { DraftEditor } from "../components/inbox/DraftEditor";
import { DraftList } from "../components/inbox/DraftList";
import { EvidencePanel } from "../components/inbox/EvidencePanel";
import { ScheduleOptionsOverlay } from "../components/scheduler/ScheduleOptionsOverlay";
import { useI18n } from "../i18n";

type SelectedReview =
  | { kind: "draft"; draft: WorkItemDraft }
  | { kind: "input"; input: CanonicalInput }
  | null;

export function InboxPage() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const draftsQuery = useQuery({ queryKey: ["drafts"], queryFn: () => api.getDrafts("pending_review") });
  const focusDraftId = searchParams.get("draftId");
  const focusInputId = searchParams.get("inputId");
  const inputQuery = useQuery({
    queryKey: ["input", focusInputId],
    queryFn: () => api.getInput(focusInputId!),
    enabled: Boolean(focusInputId),
  });

  const [selectedReview, setSelectedReview] = useState<SelectedReview>(null);
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<"task" | "event" | "unknown">("task");
  const [deadlineAt, setDeadlineAt] = useState("");
  const [startAt, setStartAt] = useState("");
  const [endAt, setEndAt] = useState("");
  const [duration, setDuration] = useState(60);
  const [priority, setPriority] = useState(60);
  const [scheduleOverlay, setScheduleOverlay] = useState<{
    workItemId: string;
    options: ScheduleOption[];
    errorMessage?: string;
  } | null>(null);
  const [editorErrorMessage, setEditorErrorMessage] = useState("");

  const selectedDraft = selectedReview?.kind === "draft" ? selectedReview.draft : null;
  const selectedInput = selectedReview?.kind === "input" ? selectedReview.input : null;
  const selectedDraftInputId = selectedDraft?.source_input_ids[0] ?? null;
  const draftSourceInputQuery = useQuery({
    queryKey: ["input", selectedDraftInputId],
    queryFn: () => api.getInput(selectedDraftInputId!),
    enabled: Boolean(selectedDraftInputId),
  });

  useEffect(() => {
    if (focusDraftId) {
      const focusedDraft = draftsQuery.data?.find((item) => item.draft_id === focusDraftId);
      if (
        focusedDraft &&
        (selectedReview?.kind !== "draft" || selectedReview.draft.draft_id !== focusedDraft.draft_id)
      ) {
        hydrate(focusedDraft);
      }
      return;
    }

    if (focusInputId) {
      const draftFromInput = draftsQuery.data?.find((item) => item.source_input_ids.includes(focusInputId));
      if (
        draftFromInput &&
        (selectedReview?.kind !== "draft" || selectedReview.draft.draft_id !== draftFromInput.draft_id)
      ) {
        hydrate(draftFromInput);
        return;
      }
      if (
        inputQuery.data &&
        (selectedReview?.kind !== "input" || selectedReview.input.input_id !== inputQuery.data.input_id)
      ) {
        showInput(inputQuery.data);
      }
      return;
    }

    const first = draftsQuery.data?.[0] ?? null;
    if (!selectedReview && first) {
      hydrate(first);
    }
  }, [draftsQuery.data, focusDraftId, focusInputId, inputQuery.data, selectedReview]);

  const patchMutation = useMutation({
    mutationFn: () =>
      api.patchDraft(selectedDraft!.draft_id, {
        candidate_kind: kind,
        title,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
        start_at: startAt ? new Date(startAt).toISOString() : null,
        end_at: endAt ? new Date(endAt).toISOString() : null,
        estimated_duration_min: duration,
        priority_score: priority,
      }),
    onSuccess: (draft) => {
      setEditorErrorMessage("");
      hydrate(draft);
    },
  });

  const confirmMutation = useMutation({
    mutationFn: (confirmKind: "task" | "event") =>
      api.confirmDraft(selectedDraft!.draft_id, {
        kind: confirmKind,
        title,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
        start_at: startAt ? new Date(startAt).toISOString() : null,
        end_at: endAt ? new Date(endAt).toISOString() : null,
        estimated_duration_min: duration,
        priority_score: priority,
      }),
    onSuccess: async () => {
      setEditorErrorMessage("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["work-items"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      clearFocusParams();
      const next = draftsQuery.data?.find((item) => item.draft_id !== selectedDraft?.draft_id) ?? null;
      if (next) hydrate(next);
      else setSelectedReview(null);
    },
  });

  const confirmAndScheduleMutation = useMutation({
    mutationFn: async () => {
      const workItem = await api.confirmDraft(selectedDraft!.draft_id, {
        kind: "task",
        title,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
        start_at: startAt ? new Date(startAt).toISOString() : null,
        end_at: endAt ? new Date(endAt).toISOString() : null,
        estimated_duration_min: duration,
        priority_score: priority,
      });
      try {
        const options = await api.getScheduleOptions(workItem.id);
        return { workItem, options, scheduleErrorMessage: "" };
      } catch (error) {
        if (error instanceof APIError && error.code?.startsWith("schedule_")) {
          return {
            workItem,
            options: [],
            scheduleErrorMessage: getApiErrorMessage(error, t),
          };
        }
        throw error;
      }
    },
    onSuccess: async ({ workItem, options, scheduleErrorMessage }) => {
      setEditorErrorMessage("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["work-items"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      clearFocusParams();
      setSelectedReview(null);
      setScheduleOverlay({
        workItemId: workItem.id,
        options,
        errorMessage: scheduleErrorMessage || undefined,
      });
    },
    onError: (error) => setEditorErrorMessage(getApiErrorMessage(error, t)),
  });

  const ignoreMutation = useMutation({
    mutationFn: () => api.ignoreDraft(selectedDraft!.draft_id),
    onSuccess: async () => {
      setEditorErrorMessage("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      clearFocusParams();
      setSelectedReview(null);
    },
  });

  const analyzeInputMutation = useMutation({
    mutationFn: (inputId: string) => api.analyzeInput(inputId),
    onSuccess: async (draft) => {
      setEditorErrorMessage("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      clearFocusParams();
      hydrate(draft);
    },
  });

  return (
    <div className="page-grid two-column">
      <DraftList
        drafts={draftsQuery.data ?? []}
        selectedDraftId={selectedDraft?.draft_id ?? null}
        loading={draftsQuery.isPending}
        onSelect={selectDraft}
      />
      <section className="panel">
        {selectedDraft ? (
          <div className="stack">
            <DraftEditor
              draft={selectedDraft}
              title={title}
              kind={kind}
              deadlineAt={deadlineAt}
              startAt={startAt}
              endAt={endAt}
              duration={duration}
              priority={priority}
              errorMessage={editorErrorMessage}
              onTitleChange={setTitle}
              onKindChange={setKind}
              onDeadlineChange={setDeadlineAt}
              onStartChange={setStartAt}
              onEndChange={setEndAt}
              onDurationChange={setDuration}
              onPriorityChange={setPriority}
              onSave={() => patchMutation.mutate()}
              onConfirmTask={() => confirmMutation.mutate("task")}
              onConfirmEvent={() => confirmMutation.mutate("event")}
              onConfirmAndSchedule={() => confirmAndScheduleMutation.mutate()}
              onIgnore={() => ignoreMutation.mutate()}
            />
            <EvidencePanel
              draft={selectedDraft}
              sourceInput={draftSourceInputQuery.data}
              loading={draftSourceInputQuery.isPending}
            />
          </div>
        ) : selectedInput ? (
          <div className="stack">
            <div className="section-header">
              <div className="compact-stack">
                <span className="badge">input</span>
                <h3>{t("inbox.inputPreview")}</h3>
              </div>
              <button
                type="button"
                className="primary-button"
                onClick={() => analyzeInputMutation.mutate(selectedInput.input_id)}
              >
                {t("actions.analyze")}
              </button>
            </div>
            <p className="muted-text">{t("inbox.noDraftForInput")}</p>
            <section className="drawer-section stack">
              <h4>{t("inbox.rawText")}</h4>
              <pre className="source-snapshot">{extractInputRawText(selectedInput)}</pre>
            </section>
            <section className="drawer-section stack">
              <h4>{t("inbox.source")}</h4>
              <div className="key-value-grid">
                <div>
                  <span className="muted-text">{t("inbox.sourceLabel")}</span>
                  <strong>{getStringField(selectedInput.traceability, "source_label") ?? t("workItem.unknown")}</strong>
                </div>
                <div>
                  <span className="muted-text">{t("inbox.traceability")}</span>
                  <strong>{getStringField(selectedInput.visibility, "traceability_level") ?? t("workItem.unknown")}</strong>
                </div>
              </div>
            </section>
          </div>
        ) : (
          <p className="muted-text">
            {draftsQuery.isPending
              ? t("inbox.loading")
              : draftsQuery.data?.length
                ? t("inbox.reviewHint")
                : t("inbox.empty")}
          </p>
        )}
      </section>
      {scheduleOverlay ? (
        <ScheduleOptionsOverlay
          workItemId={scheduleOverlay.workItemId}
          options={scheduleOverlay.options}
          errorMessage={scheduleOverlay.errorMessage}
          onClose={() => setScheduleOverlay(null)}
        />
      ) : null}
    </div>
  );

  function clearFocusParams() {
    if (!focusDraftId && !focusInputId) {
      return;
    }
    const next = new URLSearchParams(searchParams);
    next.delete("draftId");
    next.delete("inputId");
    setSearchParams(next, { replace: true });
  }

  function selectDraft(draft: WorkItemDraft) {
    clearFocusParams();
    hydrate(draft);
  }

  function showInput(input: CanonicalInput) {
    setEditorErrorMessage("");
    setSelectedReview({ kind: "input", input });
  }

  function hydrate(draft: WorkItemDraft) {
    setEditorErrorMessage("");
    setSelectedReview({ kind: "draft", draft });
    setTitle(String(draft.title.value));
    setKind(draft.candidate_kind);
    const hardDeadline = draft.time.hard_deadline as { value?: string } | null | undefined;
    setDeadlineAt(hardDeadline?.value ? hardDeadline.value.slice(0, 16) : "");
    const startValue = typeof draft.time.start_at === "string" ? draft.time.start_at : null;
    const endValue = typeof draft.time.end_at === "string" ? draft.time.end_at : null;
    setStartAt(startValue ? startValue.slice(0, 16) : "");
    setEndAt(endValue ? endValue.slice(0, 16) : "");
    setDuration(Number(draft.duration.estimated_min ?? 60));
    setPriority(Number(draft.priority.adjusted_score ?? 60));
  }
}

function extractInputRawText(input: CanonicalInput) {
  const content = input.content as Record<string, unknown>;
  const rawText = content.raw_text_snapshot ?? content.normalized_text ?? content.raw_text;
  if (typeof rawText === "string" && rawText.length > 0) {
    return rawText;
  }
  return JSON.stringify(content, null, 2);
}

function getStringField(record: Record<string, unknown>, key: string): string | null {
  const value = record[key];
  return typeof value === "string" && value.length > 0 ? value : null;
}
