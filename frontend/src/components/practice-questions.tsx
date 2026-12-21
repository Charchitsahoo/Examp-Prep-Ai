"use client";

import { type FormEvent, useState } from "react";
import type { Evidence, TopicRow } from "@/lib/analysis";
import { api } from "@/lib/api";
import { Card, ErrorBanner, Loading, buttonClass, inputClass } from "./ui";

const TYPES = {
  short_answer: "Short",
  long_answer: "Long",
  numerical: "Numerical",
  conceptual: "Conceptual",
  programming: "Programming",
};

interface Made {
  previous: (Evidence & { topic: string })[];
  generated: {
    topic: string;
    type: keyof typeof TYPES;
    text: string;
    origin: "rephrased" | "ai_generated";
    source: Evidence | null;
  }[];
  warning: string | null;
}

function sourceUrl(e: Evidence) {
  return `/api/documents/${e.document_id}/file${e.page ? `#page=${e.page}` : ""}`;
}

function SourceLink({ item }: { item: Evidence }) {
  return (
    <a
      href={sourceUrl(item)}
      target="_blank"
      rel="noreferrer"
      className="text-indigo-700 hover:underline"
    >
      {item.year ?? item.filename}, Q{item.number}
    </a>
  );
}

export function PracticeQuestions({
  subjectId,
  topics,
}: {
  subjectId: string;
  topics: TopicRow[];
}) {
  const [topicId, setTopicId] = useState("");
  const [types, setTypes] = useState<string[]>(Object.keys(TYPES));
  const [made, setMade] = useState<Made>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function generate(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      setMade(
        await api<Made>(`/subjects/${subjectId}/important-questions`, "POST", {
          topic_ids: topicId ? [topicId] : [],
          types,
          count: 5,
        }),
      );
    } catch (e) {
      setMade(undefined);
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <Card className="mt-6">
      <h2 className="font-medium">Important questions</h2>
      <form onSubmit={generate} className="mt-3 flex flex-wrap items-center gap-3 text-sm">
        <select
          className={inputClass}
          aria-label="Topic"
          value={topicId}
          onChange={(e) => setTopicId(e.target.value)}
        >
          <option value="">Top 3 topics</option>
          {topics.map((t) => (
            <option key={t.topic_id} value={t.topic_id}>
              {t.name}
            </option>
          ))}
        </select>
        {Object.entries(TYPES).map(([value, label]) => (
          <label key={value} className="flex items-center gap-1">
            <input
              type="checkbox"
              className="accent-indigo-600"
              checked={types.includes(value)}
              onChange={(e) =>
                setTypes(e.target.checked ? [...types, value] : types.filter((t) => t !== value))
              }
            />
            {label}
          </label>
        ))}
        <button className={buttonClass} disabled={busy || types.length === 0}>
          Get questions
        </button>
      </form>
      <div className="mt-3">
        <ErrorBanner message={error} />
      </div>
      {busy && <Loading label="Writing questions" />}
      {made && !busy && (
        <>
          <h3 className="mt-2 text-sm font-medium">Previously asked</h3>
          {made.previous.length === 0 && (
            <p className="text-sm text-slate-500">No past question on this topic.</p>
          )}
          <ul className="mt-1 space-y-2 text-sm">
            {made.previous.map((q) => (
              <li key={q.question_id}>
                {q.text}
                <span className="block text-xs text-slate-500">
                  {q.topic} · <SourceLink item={q} />
                  {q.marks !== null && ` · ${q.marks} marks`}
                </span>
              </li>
            ))}
          </ul>
          <h3 className="mt-5 text-sm font-medium">Practice questions written by AI</h3>
          <p className="text-xs text-slate-500">These are not from any past paper.</p>
          {made.warning && <p className="mt-1 text-sm text-amber-800">{made.warning}</p>}
          <ul className="mt-2 space-y-2 text-sm">
            {made.generated.map((q) => (
              <li key={q.text}>
                {q.text}
                <span className="block text-xs text-slate-500">
                  <span className="rounded bg-amber-100 px-1.5 text-amber-900">
                    {q.origin === "rephrased" ? "Rephrased" : "AI-generated"}
                  </span>{" "}
                  {q.topic} · {TYPES[q.type]}
                  {q.source && (
                    <>
                      {" "}
                      · based on <SourceLink item={q.source} />
                    </>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}
