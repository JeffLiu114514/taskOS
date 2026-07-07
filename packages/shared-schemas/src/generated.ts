export type WorkItemKind = "task" | "event";
export type WorkItemStatus =
  | "backlog"
  | "ready"
  | "scheduled"
  | "in_progress"
  | "completed"
  | "cancelled";

export interface CanonicalInput {
  input_id: string;
  schema_version: string;
  source: Record<string, unknown>;
  visibility: Record<string, unknown>;
  content: Record<string, unknown>;
  source_identity: Record<string, unknown>;
  time: Record<string, unknown>;
  thread: Record<string, unknown>;
  attachments: unknown[];
  traceability: Record<string, unknown>;
}

export interface WorkItemDraft {
  draft_id: string;
  source_input_ids: string[];
  candidate_kind: WorkItemKind | "unknown";
  candidate_type: string;
  status: string;
  item_kind: Record<string, unknown>;
  title: Record<string, unknown>;
  project?: Record<string, unknown> | null;
  requester?: Record<string, unknown> | null;
  time: Record<string, unknown>;
  duration: Record<string, unknown>;
  constraints: Record<string, unknown>;
  dependencies: Array<Record<string, unknown>>;
  priority: Record<string, unknown>;
  evidence: Array<Record<string, unknown>>;
  traceability: Record<string, unknown>;
  user_edits?: Record<string, unknown>;
}

export interface ConfirmedWorkItem {
  id: string;
  kind: WorkItemKind;
  status: WorkItemStatus;
  title: string;
  description?: string | null;
  project?: string | null;
  priority_score: number;
  deadline_at?: string | null;
  start_at?: string | null;
  end_at?: string | null;
  estimated_duration_min?: number | null;
  provenance: Record<string, unknown>;
  traceability: Record<string, unknown>;
  locked: boolean;
  payload?: Record<string, unknown>;
}

export interface ScheduleBlock {
  id: string;
  work_item_id: string;
  title: string;
  start_at: string;
  end_at: string;
  status: string;
  reason_codes: string[];
  payload?: Record<string, unknown>;
}

export interface Setting {
  key: string;
  value_json: unknown;
  updated_at: string;
}

export interface LogEvent {
  id: string;
  timestamp: string;
  severity: "debug" | "info" | "warning" | "error";
  stage: string;
  message: string;
  related_ids: Record<string, string | null>;
  details_json: Record<string, unknown>;
}
