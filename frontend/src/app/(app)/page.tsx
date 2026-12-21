"use client";

import { BookOpen, FileStack, FileText, TrendingUp } from "lucide-react";
import Link from "next/link";
import { Card, EmptyState, ErrorBanner, Loading, PageHeader, buttonClass } from "@/components/ui";
import { DOC_TYPE_LABELS, type Dashboard } from "@/lib/api";
import { useApi } from "@/lib/use-api";

export default function DashboardPage() {
  const { data, error } = useApi<Dashboard>("/dashboard");

  const stats = data && [
    { label: "Uploaded PDFs", value: data.total_documents, icon: FileStack },
    { label: "Analysed question papers", value: data.question_papers, icon: FileText },
    { label: "Subjects", value: data.subjects, icon: BookOpen },
    {
      label: "Preparation progress",
      value: data.progress_percent === null ? "—" : `${data.progress_percent}%`,
      icon: TrendingUp,
      note: data.progress_percent === null ? "Needs a study plan" : "Topics marked done",
    },
  ];

  return (
    <>
      <PageHeader title="Dashboard" subtitle="Your preparation at a glance." />
      <ErrorBanner message={error} />
      {!data && !error && <Loading />}
      {stats && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {stats.map(({ label, value, icon: Icon, note }) => (
            <Card key={label}>
              <Icon className="h-5 w-5 text-indigo-600" aria-hidden />
              <p className="mt-3 text-3xl font-semibold">{value}</p>
              <p className="text-sm text-slate-500">{label}</p>
              {note && <p className="text-xs text-slate-400">{note}</p>}
            </Card>
          ))}
        </div>
      )}
      {data && data.recent_analyses.length > 0 && (
        <Card className="mt-6">
          <h2 className="font-medium">Recently analysed subjects</h2>
          <ul className="mt-3 divide-y divide-slate-100">
            {data.recent_analyses.map((a) => (
              <li key={a.subject_id} className="flex justify-between gap-4 py-2 text-sm">
                <Link href="/analysis" className="truncate text-indigo-700 hover:underline">
                  {a.name}
                </Link>
                <span className="shrink-0 text-slate-500">
                  {new Date(a.analysed_at).toLocaleDateString()}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {data && (
        <Card className="mt-6">
          <h2 className="font-medium">Recent uploads</h2>
          {data.recent_documents.length === 0 ? (
            <EmptyState icon={FileText} title="No documents yet">
              <p>Upload a syllabus and a few previous-year question papers to get started.</p>
              <Link href="/documents" className={`${buttonClass} mt-4`}>
                Upload PDFs
              </Link>
            </EmptyState>
          ) : (
            <ul className="mt-3 divide-y divide-slate-100">
              {data.recent_documents.map((doc) => (
                <li key={doc.id} className="flex justify-between gap-4 py-2 text-sm">
                  <span className="truncate">{doc.filename}</span>
                  <span className="shrink-0 text-slate-500">{DOC_TYPE_LABELS[doc.doc_type]}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </>
  );
}
