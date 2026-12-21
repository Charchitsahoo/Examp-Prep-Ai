"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { ORIGIN_LABELS, type Results, type Test } from "@/lib/mock";
import { Card, ErrorBanner, Loading, buttonClass, inputClass } from "./ui";

/** Answers are kept in the browser while writing, so a reload does not lose them. */
const draftKey = (testId: string) => `mock-draft-${testId}`;

function loadDraft(testId: string): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(draftKey(testId)) ?? "{}");
  } catch {
    return {};
  }
}

function clock(seconds: number) {
  const parts = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60];
  return parts.map((p) => String(p).padStart(2, "0")).join(":");
}

export function Exam({ test, onDone }: { test: Test; onDone: () => void }) {
  const [answers, setAnswers] = useState(() => loadDraft(test.id));
  const [left, setLeft] = useState(test.seconds_left ?? 0);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const latest = useRef(answers);
  const sent = useRef(false);

  useEffect(() => {
    latest.current = answers;
    localStorage.setItem(draftKey(test.id), JSON.stringify(answers));
  }, [answers, test.id]);

  const submit = useCallback(async () => {
    if (sent.current) return;
    sent.current = true;
    setBusy(true);
    setError(undefined);
    try {
      await api<Results>(`/mock-tests/${test.id}/submit`, "POST", {
        answers: Object.entries(latest.current).map(([question_id, text]) => ({
          question_id,
          text,
        })),
      });
      localStorage.removeItem(draftKey(test.id));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
      sent.current = false;
    }
    // Also on failure: the answers may be saved and only the marking outstanding.
    onDone();
  }, [test.id, onDone]);

  useEffect(() => {
    // Count against a fixed deadline, so a throttled background tab stays accurate.
    const deadline = Date.now() + (test.seconds_left ?? 0) * 1000;
    const timer = setInterval(() => {
      const remaining = Math.max(0, Math.round((deadline - Date.now()) / 1000));
      setLeft(remaining);
      if (remaining === 0) {
        clearInterval(timer);
        submit();
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [test.seconds_left, submit]);

  const unanswered = test.questions.filter((q) => !answers[q.id]?.trim()).length;

  return (
    <>
      <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-slate-200 bg-slate-50 py-3">
        <p
          role="timer"
          className={`text-xl font-semibold tabular-nums ${left < 300 ? "text-red-600" : ""}`}
        >
          {clock(left)}
          {left < 300 && <span className="ml-2 text-xs font-normal">Less than 5 minutes</span>}
        </p>
        <button
          className={buttonClass}
          disabled={busy}
          onClick={() => {
            const warning = unanswered ? `${unanswered} question(s) are blank. ` : "";
            if (window.confirm(`${warning}Submit your answers?`)) submit();
          }}
        >
          Submit
        </button>
      </div>
      <ErrorBanner message={error} />
      {busy && <Loading label="Marking your answers" />}
      {test.questions.map((q, index) => (
        <Card key={q.id} className="mt-4">
          <p className="text-xs text-slate-500">
            {q.section} · Question {index + 1} · {q.marks} marks · {ORIGIN_LABELS[q.origin]}
          </p>
          <p className="mt-1 text-sm whitespace-pre-wrap">{q.text}</p>
          <textarea
            className={`${inputClass} mt-3 w-full`}
            rows={q.marks > 5 ? 8 : 4}
            aria-label={`Answer to question ${index + 1}`}
            maxLength={10000}
            disabled={busy}
            value={answers[q.id] ?? ""}
            onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
          />
        </Card>
      ))}
    </>
  );
}
