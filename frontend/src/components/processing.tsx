"use client";

import { Loader2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Doc, Page } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { Questions, Syllabus } from "./extracted";
import { ErrorBanner, Loading } from "./ui";

const EXTRACTION = {
  none: null,
  queued: "Analysis queued",
  running: "Analysing…",
  done: "Analysed",
  failed: "Analysis failed",
};

const SEARCH_INDEX = {
  none: null,
  queued: "Indexing…",
  running: "Indexing…",
  done: "Searchable",
  failed: "Search indexing failed. Reprocess to retry.",
};

const STATUS = {
  uploaded: { label: "Queued", style: "bg-slate-100 text-slate-600" },
  processing: { label: "Processing", style: "bg-amber-100 text-amber-800" },
  processed: { label: "Processed", style: "bg-emerald-100 text-emerald-800" },
  failed: { label: "Failed", style: "bg-red-100 text-red-700" },
};

export function DocumentStatus({ doc }: { doc: Doc }) {
  const { label, style } = STATUS[doc.status];
  return (
    <div role="status">
      <span className={`inline-flex items-center gap-1 rounded-full px-2 py-1 text-xs ${style}`}>
        {doc.status === "processing" && <Loader2 className="h-3 w-3 animate-spin" aria-hidden />}
        {label}
      </span>
      {doc.ocr_pages > 0 && (
        <span className="mt-1 block text-xs text-slate-400">
          OCR on {doc.ocr_pages} page{doc.ocr_pages === 1 ? "" : "s"}
        </span>
      )}
      {doc.error && <span className="mt-1 block max-w-40 text-xs text-red-600">{doc.error}</span>}
      {EXTRACTION[doc.extraction_status] && (
        <span
          className={`mt-1 block text-xs ${
            doc.extraction_status === "failed" ? "text-red-600" : "text-slate-500"
          }`}
        >
          {EXTRACTION[doc.extraction_status]}
        </span>
      )}
      {SEARCH_INDEX[doc.index_status] && (
        <span
          className={`mt-1 block max-w-44 text-xs ${
            doc.index_status === "failed" ? "text-red-600" : "text-slate-400"
          }`}
        >
          {SEARCH_INDEX[doc.index_status]}
        </span>
      )}
      {doc.extraction_error && (
        <span className="block max-w-44 text-xs text-red-600">{doc.extraction_error}</span>
      )}
    </div>
  );
}

function PageText({ documentId }: { documentId: string }) {
  const { data, error } = useApi<Page[]>(`/documents/${documentId}/pages`);
  if (error) return <ErrorBanner message={error} />;
  if (!data) return <Loading />;
  return data.map((page) => (
    <section key={page.page_number} className="mb-5">
      <h3 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
        Page {page.page_number}
        {page.ocr_used && " · read by OCR"}
      </h3>
      <pre className="mt-2 font-sans text-sm whitespace-pre-wrap">
        {page.text || "(no text on this page)"}
      </pre>
    </section>
  ));
}

/** Shows what was extracted, so problems are visible before analysis relies on it. */
export function PageViewer({
  doc,
  onClose,
  onAnalyse,
}: {
  doc: Doc;
  onClose: () => void;
  onAnalyse: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const analysable = doc.doc_type === "syllabus" || doc.doc_type === "question_paper";
  const [tab, setTab] = useState<"result" | "text">(analysable ? "result" : "text");
  const busy = doc.extraction_status === "queued" || doc.extraction_status === "running";
  const resultLabel = doc.doc_type === "syllabus" ? "Syllabus" : "Questions";

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-label={`Extracted content of ${doc.filename}`}
      className="m-auto max-h-[85vh] w-[min(48rem,95vw)] rounded-xl p-0 shadow-xl backdrop:bg-slate-900/40"
    >
      <header className="sticky top-0 border-b border-slate-200 bg-white px-5 py-3">
        <div className="flex items-center justify-between gap-4">
          <h2 className="truncate font-medium">{doc.filename}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded p-1 hover:bg-slate-100">
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
        {analysable && (
          <div className="mt-2 flex items-center gap-2 text-sm">
            {(["result", "text"] as const).map((name) => (
              <button
                key={name}
                onClick={() => setTab(name)}
                aria-pressed={tab === name}
                className={`rounded-lg px-3 py-1 ${
                  tab === name ? "bg-indigo-50 text-indigo-700" : "text-slate-600"
                }`}
              >
                {name === "result" ? resultLabel : "Page text"}
              </button>
            ))}
            <button
              onClick={onAnalyse}
              disabled={busy}
              className="ml-auto text-indigo-700 hover:underline disabled:opacity-50"
            >
              {busy ? "Analysing…" : "Run analysis again"}
            </button>
          </div>
        )}
      </header>
      <div className="p-5">
        {tab === "text" && <PageText documentId={doc.id} />}
        {tab === "result" && (
          <>
            <ErrorBanner message={doc.extraction_error ?? undefined} />
            {/* Remount when a run finishes, so new results are fetched. */}
            {doc.doc_type === "syllabus" ? (
              <Syllabus key={doc.extraction_status} documentId={doc.id} />
            ) : (
              <Questions key={doc.extraction_status} documentId={doc.id} />
            )}
          </>
        )}
      </div>
    </dialog>
  );
}
