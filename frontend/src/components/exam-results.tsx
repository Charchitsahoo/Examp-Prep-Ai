"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { ORIGIN_LABELS, type Results } from "@/lib/mock";
import { useApi } from "@/lib/use-api";
import { Card, ErrorBanner, Loading, buttonClass } from "./ui";

export function ExamResults({ testId }: { testId: string }) {
  const { data, error, reload } = useApi<Results>(`/mock-tests/${testId}/results`);
  const [actionError, setActionError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function retry() {
    setBusy(true);
    setActionError(undefined);
    try {
      await api(`/mock-tests/${testId}/submit`, "POST", { answers: [] });
    } catch (e) {
      setActionError((e as Error).message);
    }
    setBusy(false);
    reload();
  }

  if (!data) return error ? <ErrorBanner message={error} /> : <Loading />;
  const marked = data.status === "evaluated";

  return (
    <>
      <ErrorBanner message={actionError} />
      <Card>
        {marked ? (
          <p className="text-3xl font-semibold">
            {data.score} <span className="text-lg text-slate-500">/ {data.total_marks} marks</span>
          </p>
        ) : (
          <>
            <p className="text-sm">Your answers are saved but not yet marked.</p>
            <button className={`${buttonClass} mt-3`} onClick={retry} disabled={busy}>
              Mark now
            </button>
            {busy && <Loading label="Marking your answers" />}
          </>
        )}
        {data.late && (
          <p className="mt-1 text-sm text-amber-800">Submitted after the time limit.</p>
        )}
        {marked && (
          <p className="mt-1 text-xs text-slate-500">
            AI judged which points each answer covers; the points are AI-written, not an official
            scheme. Treat the score as a guide.
          </p>
        )}
      </Card>

      {data.topics.length > 0 && (
        <Card className="mt-6">
          <h2 className="font-medium">By topic, weakest first</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {data.topics.map((t) => (
              <li key={t.topic} className="flex flex-wrap items-center gap-3">
                <span className="min-w-40 flex-1">
                  {t.topic}
                  {t.weak && (
                    <span className="ml-2 rounded bg-red-100 px-1.5 text-xs text-red-800">
                      Weak
                    </span>
                  )}
                </span>
                <span className="h-2 w-40 rounded-r bg-slate-100">
                  <span
                    className="block h-2 rounded-r bg-indigo-600"
                    style={{ width: `${t.percent}%` }}
                  />
                </span>
                <span className="w-28 text-right text-xs tabular-nums">
                  {t.awarded}/{t.maximum} · {t.percent}%
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {data.questions.map((q, index) => (
        <Card key={q.id} className="mt-4 text-sm">
          <p className="text-xs text-slate-500">
            Question {index + 1} · {q.topic} · {ORIGIN_LABELS[q.origin]}
            {q.source && (
              <>
                {" "}
                ·{" "}
                <a
                  href={`/api/documents/${q.source.document_id}/file${q.source.page ? `#page=${q.source.page}` : ""}`}
                  target="_blank"
                  rel="noreferrer"
                  className="text-indigo-700 underline"
                >
                  {q.source.year ?? q.source.filename}
                </a>
              </>
            )}
          </p>
          <div className="mt-1 flex justify-between gap-3">
            <p className="whitespace-pre-wrap">{q.text}</p>
            <p className="shrink-0 font-semibold">
              {q.marks_awarded ?? "–"} / {q.marks}
            </p>
          </div>
          <p className="mt-2 rounded-lg bg-slate-50 p-3 whitespace-pre-wrap">
            {q.answer || "Not answered."}
          </p>
          {q.feedback && <p className="mt-2">{q.feedback}</p>}
          {q.missing_points.length > 0 && (
            <p className="mt-2 text-slate-600">Missing: {q.missing_points.join("; ")}</p>
          )}
          {q.key_points.length > 0 && (
            <details className="mt-2">
              <summary className="cursor-pointer text-indigo-700">
                What a full answer covers
              </summary>
              <ul className="mt-1 list-disc pl-5">
                {q.key_points.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </details>
          )}
        </Card>
      ))}
    </>
  );
}
