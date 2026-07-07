import { useState } from "react";
import { useI18n } from "../../i18n";

export function HelpTooltip({
  title,
  body,
}: {
  title: Record<"zh-CN" | "en-US", string>;
  body: Record<"zh-CN" | "en-US", string>;
}) {
  const [open, setOpen] = useState(false);
  const { locale } = useI18n();

  return (
    <span className="tooltip-shell">
      <button
        type="button"
        className="icon-button"
        aria-label={title[locale]}
        onClick={() => setOpen((value) => !value)}
      >
        ?
      </button>
      {open ? (
        <div className="tooltip-card">
          <strong>{title[locale]}</strong>
          <p>{body[locale]}</p>
        </div>
      ) : null}
    </span>
  );
}
