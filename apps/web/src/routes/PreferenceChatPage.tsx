import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useI18n } from "../i18n";

export function PreferenceChatPage() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const draftsQuery = useQuery({ queryKey: ["rule-drafts"], queryFn: api.getRuleDrafts });
  const activeRulesQuery = useQuery({ queryKey: ["rules"], queryFn: api.getActiveRules });
  const sendMutation = useMutation({
    mutationFn: () => api.sendPreferenceMessage(text),
    onSuccess: async () => {
      setText("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["rule-drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["logs"] }),
      ]);
    },
  });
  const confirmMutation = useMutation({
    mutationFn: (ruleId: string) => api.confirmRule(ruleId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["rule-drafts"] }),
        queryClient.invalidateQueries({ queryKey: ["rules"] }),
      ]);
    },
  });

  return (
    <div className="page-grid two-column">
      <section className="panel">
        <div className="section-header">
          <h2>{t("preferenceChat.title")}</h2>
        </div>
        <label className="field">
          <span>Preference</span>
          <textarea
            rows={6}
            placeholder={t("preferenceChat.placeholder")}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <button type="button" className="primary-button" onClick={() => sendMutation.mutate()} disabled={!text.trim()}>
          Send
        </button>
      </section>
      <section className="stack">
        <div className="panel subpanel">
          <h4>Rule drafts</h4>
          {draftsQuery.data?.map((rule) => (
            <div key={rule.id} className="panel small-card">
              <strong>{rule.title}</strong>
              <p>{rule.rule_kind}</p>
              <button type="button" className="text-button" onClick={() => confirmMutation.mutate(rule.id)}>
                Confirm
              </button>
            </div>
          ))}
        </div>
        <div className="panel subpanel">
          <h4>Active rules</h4>
          {activeRulesQuery.data?.map((rule) => (
            <div key={rule.id}>
              <strong>{rule.title}</strong>
              <p>{rule.rule_kind}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
