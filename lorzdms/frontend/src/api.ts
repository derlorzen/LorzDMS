// Alle Aufrufe relativ (Ingress-Basispfad steht im <base href>).
export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string) {
    super(message);
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = res.statusText;
    let code: string | undefined;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      code = body.code;
    } catch {
      /* keine JSON-Antwort */
    }
    throw new ApiError(res.status, msg, code);
  }
  return res.json() as Promise<T>;
}

const H = { "X-Requested-With": "lorzdms" };

export const api = {
  get: <T,>(path: string) => fetch(`api/${path}`, { credentials: "same-origin" }).then((r) => handle<T>(r)),
  send: <T,>(method: string, path: string, body?: unknown) =>
    fetch(`api/${path}`, {
      method,
      credentials: "same-origin",
      headers: { ...H, "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    }).then((r) => handle<T>(r)),
  form: <T,>(path: string, data: FormData) =>
    fetch(`api/${path}`, { method: "POST", credentials: "same-origin", headers: H, body: data }).then((r) => handle<T>(r)),
};

export type Doc = {
  id: number;
  source_kind: string;
  original_filename: string;
  mime_type: string | null;
  state: string;
  title: string | null;
  document_type: string | null;
  sender: string | null;
  document_date: string | null;
  tags: string[];
  metadata: Record<string, unknown>;
  email_meta?: Record<string, unknown> | null;
  confidence: number | null;
  decision: {
    folder_drive_id?: string | null;
    confidence?: number;
    review_reasons?: string[];
    rules?: { id: number; name: string }[];
    ai?: { provider: string; model: string; reasoning?: string; uncertainties?: string[]; alternatives?: string[] } | null;
  } | null;
  target_folder_drive_id: string | null;
  target_folder_path: string | null;
  target_name: string | null;
  drive_file_id: string | null;
  drive_web_link: string | null;
  ocr_used: number;
  page_count: number | null;
  error: string | null;
  created_at: string;
  archived_at: string | null;
  duplicate_of: number | null;
  visibility: string;
  operations?: { id: number; kind: string; status: string; new_name: string; created_at: string }[];
  has_local_file?: boolean;
  cases?: CaseLink[];
  deadlines?: Deadline[];
};

export type DeadlineKind = "payment" | "cancellation" | "objection" | "response" | "appointment" | "resubmission" | "other";
export type Deadline = {
  id: number;
  document_id: number | null;
  case_id: number | null;
  title: string;
  kind: DeadlineKind;
  due_date: string;
  status: "open" | "done" | "dismissed";
  source: "manual" | "document";
  explicit: number | null;
  quote: string | null;
  remind_days: number;
  notified_stage: number;
  days_left: number;
  overdue: boolean;
  document_title?: string | null;
  document_filename?: string | null;
  case_title?: string | null;
};
export type DeadlineSummary = { overdue: number; next_7_days: number; open: number; upcoming: Deadline[] };
export type CaseLink = { id: number; title: string; status: string; reference: string | null; source: string };
export type Case = {
  id: number;
  title: string;
  description: string | null;
  reference: string | null;
  status: "open" | "closed";
  created_at: string;
  updated_at: string;
  closed_at: string | null;
  document_count: number;
  open_deadlines: number;
  next_due: string | null;
  documents?: (Doc & { link_source: string })[];
  deadlines?: Deadline[];
};
export type TagCount = { tag: string; count: number };

export type Folder = { id: number; account_id: number; drive_id: string; name: string; path: string; role: string; description: string | null };
export type Me = { id: number; name: string; role: "none" | "viewer" | "editor" | "admin" };

export type SearchPlan = {
  persons: string[];
  subtypes: string[];
  document_types: string[];
  tags: string[];
  keywords: string[];
  sender: string | null;
  date_from: string | null;
  date_to: string | null;
  source: "ki" | "regeln" | "manuell";
  note: string | null;
};
export type SearchResult = { plan: SearchPlan; note: string | null; total: number; items: Doc[]; relaxed_total: number | null };
export type HouseholdMember = { name: string; aliases: string[] };
export type SearchSettings = {
  enabled: boolean;
  base_url: string;
  model: string;
  has_own_key: boolean;
  ai_available: boolean;
  ai_reason: string | null;
  household_members: HouseholdMember[];
  documents_with_text: number;
  documents_enriched: number;
  enrich_jobs_open: number;
};
