export interface TestSummary {
  id: string;
  subject_id: string;
  title: string;
  total_marks: number;
  duration_minutes: number;
  difficulty: string;
  status: "ready" | "in_progress" | "submitted" | "evaluated";
  score: number | null;
  created_at: string;
}

export interface Question {
  id: string;
  section: string;
  marks: number;
  text: string;
  origin: "previous" | "ai_generated";
}

export interface Test extends TestSummary {
  format_source: string;
  warnings: string[];
  seconds_left: number | null;
  questions: Question[];
}

export interface QuestionResult extends Question {
  topic: string;
  answer: string;
  marks_awarded: number | null;
  feedback: string | null;
  key_points: string[];
  missing_points: string[];
  source: {
    document_id: string;
    filename: string;
    year: number | null;
    page: number | null;
  } | null;
}

export interface Results extends TestSummary {
  late: boolean;
  topics: { topic: string; awarded: number; maximum: number; percent: number; weak: boolean }[];
  questions: QuestionResult[];
}

export const STATUS_LABELS: Record<TestSummary["status"], string> = {
  ready: "Not started",
  in_progress: "In progress",
  submitted: "Awaiting marking",
  evaluated: "Marked",
};

export const ORIGIN_LABELS = { previous: "Previously asked", ai_generated: "AI-generated" };
