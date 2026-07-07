import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { ScheduleOption } from "../../api/client";
import { api } from "../../api/client";
import { useI18n } from "../../i18n";
import { formatDateTimeForLocale, formatTimeForLocale } from "../../i18n/format";
import { formatReasonCodeLabel } from "../../i18n/reasonCodes";

export function ScheduleOptionsOverlay({
  workItemId,
  options,
  errorMessage,
  onClose,
}: {
  workItemId: string;
  options: ScheduleOption[];
  errorMessage?: string;
  onClose: () => void;
}) {
  const { locale, t } = useI18n();
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: (option: ScheduleOption) => api.scheduleTask(workItemId, option),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["work-items"] }),
        queryClient.invalidateQueries({ queryKey: ["schedule-blocks"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
      onClose();
    },
  });

  return (
    <div className="overlay-backdrop">
      <div className="overlay-card">
        <div className="section-header">
          <h3>{t("actions.schedule")}</h3>
          <button type="button" className="text-button" onClick={onClose}>
            {t("actions.cancel")}
          </button>
        </div>
        <div className="stack">
          {errorMessage ? <p className="error-text">{errorMessage}</p> : null}
          {options.length ? (
            options.map((option) => (
              <button
                type="button"
                className="panel action-panel"
                key={option.option_id}
                onClick={() => mutation.mutate(option)}
              >
                <strong>
                  {formatDateTimeForLocale(locale, option.start_at)} - {formatTimeForLocale(locale, option.end_at)}
                </strong>
                <span>{option.reason_codes.map((code) => formatReasonCodeLabel(t, code)).join(" · ")}</span>
              </button>
            ))
          ) : errorMessage ? null : (
            <p className="muted-text">{t("errors.noScheduleOptionsReturned")}</p>
          )}
        </div>
      </div>
    </div>
  );
}
