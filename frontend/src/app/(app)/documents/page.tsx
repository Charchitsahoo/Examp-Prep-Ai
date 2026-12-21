"use client";

import { FileText, Trash2, UploadCloud } from "lucide-react";
import { type DragEvent, type FormEvent, useState } from "react";
import {
  Card,
  EmptyState,
  ErrorBanner,
  Loading,
  PageHeader,
  buttonClass,
  inputClass,
} from "@/components/ui";
import { DOC_TYPE_LABELS, type Doc, type DocType, type Subject, api, uploadPdf } from "@/lib/api";
import { useApi } from "@/lib/use-api";

interface Upload {
  key: number;
  name: string;
  percent: number;
  error?: string;
}

let nextKey = 0;

export default function LibraryPage() {
  const documents = useApi<Doc[]>("/documents");
  const subjects = useApi<Subject[]>("/subjects");
  const [docType, setDocType] = useState<DocType>("unclassified");
  const [subjectId, setSubjectId] = useState("");
  const [year, setYear] = useState("");
  const [newSubject, setNewSubject] = useState("");
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [dragging, setDragging] = useState(false);
  const [actionError, setActionError] = useState<string>();

  const busy = uploads.some((u) => !u.error);

  function patchUpload(key: number, patch: Partial<Upload>) {
    setUploads((list) => list.map((u) => (u.key === key ? { ...u, ...patch } : u)));
  }

  async function uploadFiles(files: File[]) {
    setUploads([]);
    for (const file of files) {
      const key = nextKey++;
      setUploads((list) => [...list, { key, name: file.name, percent: 0 }]);
      const form = new FormData();
      form.append("file", file);
      form.append("doc_type", docType);
      if (subjectId) form.append("subject_id", subjectId);
      if (year) form.append("year", year);
      try {
        await uploadPdf(form, (percent) => patchUpload(key, { percent }));
        setUploads((list) => list.filter((u) => u.key !== key));
        documents.reload();
      } catch (e) {
        patchUpload(key, { error: (e as Error).message });
      }
    }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    if (!busy) uploadFiles(Array.from(event.dataTransfer.files));
  }

  async function run(action: () => Promise<unknown>) {
    setActionError(undefined);
    try {
      await action();
    } catch (e) {
      setActionError((e as Error).message);
    }
    documents.reload();
    subjects.reload();
  }

  function addSubject(event: FormEvent) {
    event.preventDefault();
    run(async () => {
      const created = await api<Subject>("/subjects", "POST", { name: newSubject });
      setSubjectId(created.id);
      setNewSubject("");
    });
  }

  function remove(doc: Doc) {
    if (window.confirm(`Permanently delete "${doc.filename}"?`)) {
      run(() => api(`/documents/${doc.id}`, "DELETE"));
    }
  }

  const update = (doc: Doc, change: Partial<Doc>) =>
    run(() => api(`/documents/${doc.id}`, "PATCH", change));

  const subjectOptions = (
    <>
      <option value="">No subject</option>
      {subjects.data?.map((s) => (
        <option key={s.id} value={s.id}>
          {s.name}
        </option>
      ))}
    </>
  );

  const typeOptions = Object.entries(DOC_TYPE_LABELS).map(([value, label]) => (
    <option key={value} value={value}>
      {label}
    </option>
  ));

  return (
    <>
      <PageHeader title="Document Library" subtitle="Syllabi, question papers and study material. PDF only." />
      <ErrorBanner message={actionError ?? documents.error ?? subjects.error} />

      <Card>
        <form onSubmit={addSubject} className="mb-4 flex flex-wrap gap-2">
          <input
            className={inputClass}
            placeholder="New subject, e.g. Data Structures"
            aria-label="New subject name"
            value={newSubject}
            onChange={(e) => setNewSubject(e.target.value)}
            maxLength={200}
            required
          />
          <button className={buttonClass}>Add subject</button>
        </form>

        <div className="grid gap-3 sm:grid-cols-3">
          <label className="grid gap-1 text-sm text-slate-600">
            Subject
            <select className={inputClass} value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
              {subjectOptions}
            </select>
          </label>
          <label className="grid gap-1 text-sm text-slate-600">
            Document type
            <select className={inputClass} value={docType} onChange={(e) => setDocType(e.target.value as DocType)}>
              {typeOptions}
            </select>
          </label>
          <label className="grid gap-1 text-sm text-slate-600">
            Exam year (optional)
            <input
              className={inputClass}
              type="number"
              min={1950}
              max={2100}
              value={year}
              onChange={(e) => setYear(e.target.value)}
            />
          </label>
        </div>

        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`mt-4 flex cursor-pointer flex-col items-center rounded-xl border-2 border-dashed p-8 text-center text-sm focus-within:ring-2 focus-within:ring-indigo-300 ${
            dragging ? "border-indigo-500 bg-indigo-50" : "border-slate-300"
          }`}
        >
          <UploadCloud className="h-8 w-8 text-indigo-600" aria-hidden />
          <span className="mt-2 font-medium">Drop PDFs here or click to choose</span>
          <span className="text-slate-500">Several files can be uploaded at once</span>
          <input
            type="file"
            accept="application/pdf,.pdf"
            multiple
            disabled={busy}
            className="sr-only"
            onChange={(e) => {
              uploadFiles(Array.from(e.target.files ?? []));
              e.target.value = "";
            }}
          />
        </label>

        {uploads.map((u) => (
          <div key={u.key} className="mt-3 text-sm">
            <div className="flex justify-between gap-3">
              <span className="truncate">{u.name}</span>
              <span className={u.error ? "text-red-600" : "text-slate-500"}>{u.error ?? `${u.percent}%`}</span>
            </div>
            {!u.error && (
              <progress className="h-1.5 w-full accent-indigo-600" value={u.percent} max={100} />
            )}
          </div>
        ))}
      </Card>

      <Card className="mt-6 overflow-x-auto">
        {!documents.data ? (
          !documents.error && <Loading />
        ) : documents.data.length === 0 ? (
          <EmptyState icon={FileText} title="Your library is empty">
            Uploaded PDFs appear here.
          </EmptyState>
        ) : (
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="text-slate-500">
              <tr>
                {["Name", "Type", "Subject", "Year", "Uploaded", "Status", ""].map((heading) => (
                  <th key={heading} className="px-2 py-2 font-medium">
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {documents.data.map((doc) => (
                <tr key={doc.id}>
                  <td className="max-w-48 px-2 py-2">
                    <a
                      href={`/api/documents/${doc.id}/file`}
                      target="_blank"
                      rel="noreferrer"
                      className="block truncate font-medium text-indigo-700 hover:underline"
                    >
                      {doc.filename}
                    </a>
                    <span className="text-xs text-slate-400">
                      {doc.page_count} page{doc.page_count === 1 ? "" : "s"} ·{" "}
                      {(doc.size_bytes / 1024 / 1024).toFixed(2)} MB
                    </span>
                  </td>
                  <td className="px-2">
                    <select
                      className={inputClass}
                      aria-label={`Type of ${doc.filename}`}
                      value={doc.doc_type}
                      onChange={(e) => update(doc, { doc_type: e.target.value as DocType })}
                    >
                      {typeOptions}
                    </select>
                  </td>
                  <td className="px-2">
                    <select
                      className={inputClass}
                      aria-label={`Subject of ${doc.filename}`}
                      value={doc.subject_id ?? ""}
                      onChange={(e) => update(doc, { subject_id: e.target.value || null })}
                    >
                      {subjectOptions}
                    </select>
                  </td>
                  <td className="px-2">{doc.year ?? "—"}</td>
                  <td className="px-2 whitespace-nowrap">{new Date(doc.created_at).toLocaleDateString()}</td>
                  <td className="px-2">
                    <span className="rounded-full bg-slate-100 px-2 py-1 text-xs capitalize">{doc.status}</span>
                  </td>
                  <td className="px-2">
                    <button
                      onClick={() => remove(doc)}
                      aria-label={`Delete ${doc.filename}`}
                      className="rounded p-2 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {documents.data && documents.data.length > 0 && (
          <p className="mt-3 text-xs text-slate-400">
            Text extraction and analysis are not available yet; they arrive in Phase 2 onwards.
          </p>
        )}
      </Card>
    </>
  );
}
