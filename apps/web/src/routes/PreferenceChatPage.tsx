import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../api/errors";
import { api } from "../api/client";
import { formatRuleKindLabel } from "../i18n/domainLabels";
import { useI18n } from "../i18n";

export function PreferenceChatPage() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const draftsQuery = useQuery({ queryKey: ["rule-drafts"], queryFn: api.getRuleDrafts });
  const activeRulesQuery = useQuery({ queryKey: ["rules"], queryFn: api.getActiveRules });
  const [errorMessage, setErrorMessage] = useState("");
  const sendMutation = useMutation({
    mutationFn: () => api.sendPreferenceMessage(text),
    onSuccess: async () => {
      setText("");
      setErrorMessage("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["rule-drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
    },
    onError: (error) => setErrorMessage(getApiErrorMessage(error, t)),
  });
  const confirmMutation = useMutation({
    mutationFn: (ruleId: string) => api.confirmRule(ruleId),
    onSuccess: async () => {
      setErrorMessage("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["rule-drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["rules"] }),
      ]);
    },
    onError: (error) => setErrorMessage(getApiErrorMessage(error, t)),
  });

  return (
    <div className="page-grid two-column">
      <section className="panel">
        <div className="section-header">
          <h2>{t("preferenceChat.title")}</h2>
        </div>
        <label className="field">
          <span>{t("preferenceChat.preferenceLabel")}</span>
          <textarea
            rows={6}
            placeholder={t("preferenceChat.placeholder")}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        {errorMessage ? <p className="error-text">{errorMessage}</p> : null}
        <button type="button" className="primary-button" onClick={() => sendMutation.mutate()} disabled={!text.trim()}>
          {t("preferenceChat.send")}
        </button>
      </section>
      <section className="stack">
        <div className="panel subpanel">
          <h4>{t("preferenceChat.ruleDrafts")}</h4>
          {!draftsQuery.isPending && !(draftsQuery.data?.length ?? 0) ? (
            <p className="muted-text">{t("preferenceChat.emptyDrafts")}</p>
          ) : null}
          {draftsQuery.data?.map((rule) => (
            <div key={rule.id} className="panel small-card">
              <strong>{rule.title}</strong>
              <p className="muted-text">{formatRuleKindLabel(t, rule.rule_kind)}</p>
              <button type="button" className="text-button" onClick={() => confirmMutation.mutate(rule.id)}>
                {t("preferenceChat.confirmRule")}
              </button>
            </div>
          ))}
        </div>
        <div className="panel subpanel">
          <h4>{t("preferenceChat.activeRules")}</h4>
          {!activeRulesQuery.isPending && !(activeRulesQuery.data?.length ?? 0) ? (
            <p className="muted-text">{t("preferenceChat.emptyActiveRules")}</p>
          ) : null}
          {activeRulesQuery.data?.map((rule) => (
            <div key={rule.id} className="compact-stack">
              <strong>{rule.title}</strong>
              <p className="muted-text">{formatRuleKindLabel(t, rule.rule_kind)}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
