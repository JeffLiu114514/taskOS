import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { CanonicalInput, WorkItemDraft } from "@taskos/shared-schemas";
import { useSearchParams } from "react-router-dom";
import { api, type ScheduleOption } from "../api/client";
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
  const [duration, setDuration] = useState(60);
  const [scheduleOverlay, setScheduleOverlay] = useState<{
    workItemId: string;
    options: ScheduleOption[];
  } | null>(null);

  const selectedDraft = selectedReview?.kind === "draft" ? selectedReview.draft : null;
  const selectedInput = selectedReview?.kind === "input" ? selectedReview.input : null;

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
        estimated_duration_min: duration,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
      }),
    onSuccess: (draft) => hydrate(draft),
  });

  const confirmMutation = useMutation({
    mutationFn: (confirmKind: "task" | "event") =>
      api.confirmDraft(selectedDraft!.draft_id, {
        kind: confirmKind,
        title,
        estimated_duration_min: duration,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
      }),
    onSuccess: async () => {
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
        estimated_duration_min: duration,
        deadline_at: deadlineAt ? new Date(deadlineAt).toISOString() : null,
      });
      const options = await api.getScheduleOptions(workItem.id);
      return { workItem, options };
    },
    onSuccess: async ({ workItem, options }) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["work-items"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      clearFocusParams();
      setSelectedReview(null);
      setScheduleOverlay({ workItemId: workItem.id, options });
    },
  });

  const ignoreMutation = useMutation({
    mutationFn: () => api.ignoreDraft(selectedDraft!.draft_id),
    onSuccess: async () => {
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
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      clearFocusParams();
      hydrate(draft);
    },
  });

  const hasDrafts = (draftsQuery.data?.length ?? 0) > 0;

  return (
    <div className="page-grid two-column">
      <section className="panel">
        <div className="section-header">
          <h2>{t("inbox.title")}</h2>
        </div>
        <div className="stack">
          {draftsQuery.isPending ? <p className="muted-text">{t("inbox.loading")}</p> : null}
          {!draftsQuery.isPending && hasDrafts
            ? draftsQuery.data!.map((draft) => (
                <button
                  key={draft.draft_id}
                  type="button"
                  className={`panel small-card${selectedDraft?.draft_id === draft.draft_id ? " selected-card" : ""}`}
                  onClick={() => selectDraft(draft)}
                >
                  <strong>{String(draft.title.value)}</strong>
                  <span>{draft.candidate_kind}</span>
                </button>
              ))
            : null}
          {!draftsQuery.isPending && !hasDrafts ? <p>{t("inbox.empty")}</p> : null}
        </div>
      </section>
      <section className="panel">
        {selectedDraft ? (
          <div className="stack">
            <label className="field">
              <span>{t("inbox.kind")}</span>
              <select value={kind} onChange={(event) => setKind(event.target.value as "task" | "event" | "unknown")}>
                <option value="task">task</option>
                <option value="event">event</option>
                <option value="unknown">unknown</option>
              </select>
            </label>
            <label className="field">
              <span>{t("inbox.titleField")}</span>
              <input value={title} onChange={(event) => setTitle(event.target.value)} />
            </label>
            <label className="field">
              <span>{t("inbox.deadlineStart")}</span>
              <input type="datetime-local" value={deadlineAt} onChange={(event) => setDeadlineAt(event.target.value)} />
            </label>
            <label className="field">
              <span>{t("inbox.duration")}</span>
              <input type="number" value={duration} onChange={(event) => setDuration(Number(event.target.value))} />
            </label>
            <div className="button-row">
              <button type="button" className="text-button" onClick={() => patchMutation.mutate()}>
                {t("actions.save")}
              </button>
              <button type="button" className="primary-button" onClick={() => confirmMutation.mutate("task")}>
                {t("actions.confirmTask")}
              </button>
              <button type="button" className="primary-button secondary-button" onClick={() => confirmMutation.mutate("event")}>
                {t("actions.confirmEvent")}
              </button>
              <button type="button" className="primary-button" onClick={() => confirmAndScheduleMutation.mutate()}>
                {t("actions.confirmAndSchedule")}
              </button>
              <button type="button" className="text-button" onClick={() => ignoreMutation.mutate()}>
                {t("actions.ignore")}
              </button>
            </div>
            <section className="panel subpanel">
              <h4>{t("inbox.evidence")}</h4>
              <pre>{JSON.stringify(selectedDraft.evidence, null, 2)}</pre>
            </section>
            <section className="panel subpanel">
              <h4>{t("inbox.source")}</h4>
              <pre>{JSON.stringify(selectedDraft.traceability, null, 2)}</pre>
            </section>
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
            <section className="panel subpanel">
              <h4>{t("inbox.rawText")}</h4>
              <pre>{extractInputRawText(selectedInput)}</pre>
            </section>
            <section className="panel subpanel">
              <h4>{t("inbox.source")}</h4>
              <pre>{JSON.stringify(selectedInput.source, null, 2)}</pre>
            </section>
            <section className="panel subpanel">
              <h4>{t("inbox.traceability")}</h4>
              <pre>{JSON.stringify(selectedInput.traceability, null, 2)}</pre>
            </section>
          </div>
        ) : (
          <p className="muted-text">
            {draftsQuery.isPending ? t("inbox.loading") : hasDrafts ? t("inbox.reviewHint") : t("inbox.detailEmpty")}
          </p>
        )}
      </section>
      {scheduleOverlay ? (
        <ScheduleOptionsOverlay
          workItemId={scheduleOverlay.workItemId}
          options={scheduleOverlay.options}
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
    setSelectedReview({ kind: "input", input });
  }

  function hydrate(draft: WorkItemDraft) {
    setSelectedReview({ kind: "draft", draft });
    setTitle(String(draft.title.value));
    setKind(draft.candidate_kind);
    const hardDeadline = draft.time.hard_deadline as { value?: string } | null | undefined;
    setDeadlineAt(hardDeadline?.value ? hardDeadline.value.slice(0, 16) : "");
    setDuration(Number(draft.duration.estimated_min ?? 60));
  }
}

function extractInputRawText(input: CanonicalInput) {
  const content = input.content as Record<string, unknown>;
  const rawText = content.raw_text;
  if (typeof rawText === "string" && rawText.length > 0) {
    return rawText;
  }
  return JSON.stringify(content, null, 2);
}
