export interface Evidence {
  question_id: string;
  document_id: string;
  filename: string;
  year: number | null;
  page: number | null;
  number: string;
  text: string;
  marks: number | null;
}

interface Numbers {
  appearances: number;
  papers: number;
  total_marks: number;
  average_marks: number | null;
  last_year: number | null;
  score: number;
  priority: "Very High" | "High" | "Medium" | "Low" | "Not yet asked";
}

export interface TopicRow extends Numbers {
  topic_id: string;
  name: string;
  unit: string;
  variations: number;
  explanation: string;
  evidence: Evidence[];
}

export interface UnitRow extends Numbers {
  unit_id: string;
  name: string;
  marks_share: number;
  marks_by_year: Record<string, number>;
}

export interface AnalysisResult {
  papers: number;
  questions: number;
  years: number[];
  topics: TopicRow[];
  units: UnitRow[];
  repeated: { text: string; papers: number; occurrences: Evidence[] }[];
  unmapped: Evidence[];
  weights: Record<string, number>;
  method: string;
  warnings: string[];
}

export interface Analysis {
  status: "none" | "queued" | "running" | "done" | "failed";
  error: string | null;
  result: AnalysisResult | null;
  analysed_at: string | null;
  stale: boolean;
}
