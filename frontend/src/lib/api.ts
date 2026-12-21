export type DocType = "unclassified" | "syllabus" | "question_paper" | "study_material";

export const DOC_TYPE_LABELS: Record<DocType, string> = {
  unclassified: "Unclassified",
  syllabus: "Syllabus",
  question_paper: "Question paper",
  study_material: "Study material",
};

export interface User {
  id: string;
  email: string;
  name: string;
}

export interface Subject {
  id: string;
  name: string;
  code: string | null;
}

export interface Doc {
  id: string;
  subject_id: string | null;
  filename: string;
  size_bytes: number;
  page_count: number;
  year: number | null;
  doc_type: DocType;
  status: "uploaded" | "processing" | "processed" | "failed";
  type_source: "none" | "auto" | "user";
  ocr_pages: number;
  error: string | null;
  extraction_status: "none" | "queued" | "running" | "done" | "failed";
  extraction_error: string | null;
  index_status: "none" | "queued" | "running" | "done" | "failed";
  index_error: string | null;
  created_at: string;
}

export interface Page {
  page_number: number;
  text: string;
  ocr_used: boolean;
}

export interface Question {
  id: string;
  parent_id: string | null;
  number: string;
  text: string;
  marks: number | null;
  section: string | null;
  question_type: string;
  page: number | null;
  verified: boolean;
}

export interface Course {
  id: string;
  name: string;
  code: string | null;
  objectives: string[];
  units: {
    id: string;
    number: string | null;
    title: string;
    marks: number | null;
    topics: {
      id: string;
      name: string;
      subtopics: string[];
      page: number | null;
      verified: boolean;
    }[];
  }[];
}

export interface SearchHit {
  chunk_id: string;
  document_id: string;
  filename: string;
  doc_type: DocType;
  year: number | null;
  page: number | null;
  text: string;
}

export interface Dashboard {
  recent_analyses: { subject_id: string; name: string; analysed_at: string }[];
  progress_percent: number | null;
  total_documents: number;
  question_papers: number;
  subjects: number;
  recent_documents: Doc[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

// The API rejects state-changing requests without this header (CSRF protection).
const CSRF = { "X-Requested-With": "examprep" };

function errorMessage(status: number, text: string): string {
  try {
    const { detail } = JSON.parse(text);
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d) => d.msg).join(". ");
  } catch {
    // not JSON: fall through to the generic message
  }
  return status >= 500
    ? "The server is unavailable. Check that the backend is running."
    : `Request failed (${status})`;
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body ? { ...CSRF, "Content-Type": "application/json" } : CSRF,
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await response.text();
  if (!response.ok) throw new ApiError(errorMessage(response.status, text), response.status);
  return (text ? JSON.parse(text) : undefined) as T;
}

/** XMLHttpRequest rather than fetch, because it reports upload progress. */
export function uploadPdf(form: FormData, onProgress: (percent: number) => void): Promise<Doc> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/documents/upload");
    xhr.setRequestHeader("X-Requested-With", CSRF["X-Requested-With"]);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () =>
      xhr.status === 201
        ? resolve(JSON.parse(xhr.responseText))
        : reject(new ApiError(errorMessage(xhr.status, xhr.responseText), xhr.status));
    xhr.onerror = () => reject(new ApiError("Network error during upload", 0));
    xhr.send(form);
  });
}

export interface Citation {
  number: number;
  document_id: string;
  filename: string;
  page: number | null;
  year: number | null;
  snippet: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  tools: string[];
  created_at: string;
}
