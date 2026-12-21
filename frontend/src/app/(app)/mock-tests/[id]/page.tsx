"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Exam } from "@/components/exam";
import { ExamResults } from "@/components/exam-results";
import { Card, ErrorBanner, Loading, PageHeader, buttonClass } from "@/components/ui";
import { api } from "@/lib/api";
import type { Test } from "@/lib/mock";
import { useApi } from "@/lib/use-api";

export default function MockTestPage() {
  const { id } = useParams<{ id: string }>();
  const { data, error, reload } = useApi<Test>(`/mock-tests/${id}`);
  const [startError, setStartError] = useState<string>();

  async function start() {
    try {
      await api(`/mock-tests/${id}/start`, "POST");
    } catch (e) {
      setStartError((e as Error).message);
    }
    reload();
  }

  return (
    <>
      <Link href="/mock-tests" className="text-sm text-indigo-700 underline">
        All tests
      </Link>
      <PageHeader
        title={data?.title ?? "Mock test"}
        subtitle={
          data
            ? `${data.total_marks} marks · ${data.duration_minutes} minutes · ${data.difficulty}`
            : ""
        }
      />
      <ErrorBanner message={error ?? startError} />
      {!data && !error && <Loading />}
      {data?.status === "ready" && (
        <Card>
          <p className="text-sm">Format {data.format_source}.</p>
          {data.warnings.length > 0 && (
            <ul className="mt-2 text-sm text-amber-800">
              {data.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-sm text-slate-500">
            The timer starts when you begin and keeps running if you leave the page. Keep this tab
            open: answers are submitted automatically when time ends.
          </p>
          <button className={`${buttonClass} mt-4`} onClick={start}>
            Start test
          </button>
        </Card>
      )}
      {data?.status === "in_progress" && <Exam test={data} onDone={reload} />}
      {(data?.status === "submitted" || data?.status === "evaluated") && (
        <ExamResults testId={data.id} />
      )}
    </>
  );
}
