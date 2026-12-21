"use client";

import { BarChart3 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AnalysisView } from "@/components/analysis-view";
import { PracticeQuestions } from "@/components/practice-questions";
import {
  Card,
  EmptyState,
  ErrorBanner,
  Loading,
  PageHeader,
  buttonClass,
  inputClass,
} from "@/components/ui";
import type { Analysis } from "@/lib/analysis";
import { type Subject, api } from "@/lib/api";
import { useApi } from "@/lib/use-api";

function SubjectAnalysis({ subjectId }: { subjectId: string }) {
  const { data, error, reload } = useApi<Analysis>(`/subjects/${subjectId}/analysis`);
  const [actionError, setActionError] = useState<string>();
  const pending = data?.status === "queued" || data?.status === "running";

  useEffect(() => {
    if (!pending) return;
    const timer = setInterval(reload, 2000);
    return () => clearInterval(timer);
  }, [pending, reload]);

  async function start() {
    setActionError(undefined);
    try {
      await api(`/subjects/${subjectId}/analysis`, "POST");
    } catch (e) {
      setActionError((e as Error).message);
    }
    reload();
  }

  if (!data) return error ? <ErrorBanner message={error} /> : <Loading />;
  const result = data.result;

  return (
    <>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button className={buttonClass} onClick={start} disabled={pending}>
          {result ? "Run analysis again" : "Analyse this subject"}
        </button>
        {data.analysed_at && (
          <span className="text-xs text-slate-500">
            Last analysed {new Date(data.analysed_at).toLocaleString()}
          </span>
        )}
      </div>
      {pending && <Loading label="Analysing your papers" />}
      <div className="mt-3">
        <ErrorBanner message={actionError ?? (data.status === "failed" ? data.error! : undefined)} />
      </div>
      {result && (data.stale || result.warnings.length > 0) && (
        <ul className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          {data.stale && <li>Your documents have changed. Run the analysis again.</li>}
          {result.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      {result && <AnalysisView result={result} />}
      {result && <PracticeQuestions subjectId={subjectId} topics={result.topics} />}
      {!result && !pending && (
        <Card className="mt-4">
          <EmptyState icon={BarChart3} title="No analysis yet">
            Assign one syllabus and your previous-year papers to this subject in the{" "}
            <Link href="/documents" className="text-indigo-700 underline">
              Library
            </Link>
            , then run the analysis.
          </EmptyState>
        </Card>
      )}
    </>
  );
}

export default function AnalysisPage() {
  const subjects = useApi<Subject[]>("/subjects");
  const [chosen, setChosen] = useState("");
  const subjectId = chosen || subjects.data?.[0]?.id;

  return (
    <>
      <PageHeader
        title="Analysis"
        subtitle="Important topics, repeated questions and marks distribution."
      />
      <ErrorBanner message={subjects.error} />
      {!subjects.data && !subjects.error && <Loading />}
      {subjects.data?.length === 0 && (
        <Card>
          <EmptyState icon={BarChart3} title="No subjects yet">
            Create a subject in the{" "}
            <Link href="/documents" className="text-indigo-700 underline">
              Library
            </Link>{" "}
            and add your documents to it.
          </EmptyState>
        </Card>
      )}
      {subjectId && (
        <>
          <select
            className={inputClass}
            aria-label="Subject"
            value={subjectId}
            onChange={(e) => setChosen(e.target.value)}
          >
            {subjects.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          {/* Keyed so switching subject never shows the previous one's results. */}
          <SubjectAnalysis key={subjectId} subjectId={subjectId} />
        </>
      )}
    </>
  );
}
