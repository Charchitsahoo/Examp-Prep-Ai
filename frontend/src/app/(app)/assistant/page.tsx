"use client";

import { Search } from "lucide-react";
import { type FormEvent, useState } from "react";
import {
  Card,
  EmptyState,
  ErrorBanner,
  Loading,
  PageHeader,
  buttonClass,
  inputClass,
} from "@/components/ui";
import { DOC_TYPE_LABELS, type SearchHit, type Subject, api } from "@/lib/api";
import { useApi } from "@/lib/use-api";

export default function AssistantPage() {
  const subjects = useApi<Subject[]>("/subjects");
  const [query, setQuery] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [hits, setHits] = useState<SearchHit[]>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function search(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      setHits(
        await api<SearchHit[]>("/search", "POST", { query, subject_id: subjectId || null }),
      );
    } catch (e) {
      setHits(undefined);
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <>
      <PageHeader
        title="Study Assistant"
        subtitle="Find passages in your materials. Conversational answers arrive in Phase 6."
      />
      <ErrorBanner message={error ?? subjects.error} />
      <Card>
        <form onSubmit={search} className="flex flex-wrap gap-2">
          <input
            className={`${inputClass} min-w-48 flex-1`}
            placeholder="e.g. collision handling in hashing"
            aria-label="Search your materials"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            required
            minLength={2}
            maxLength={500}
          />
          <select
            className={inputClass}
            aria-label="Subject"
            value={subjectId}
            onChange={(e) => setSubjectId(e.target.value)}
          >
            <option value="">All subjects</option>
            {subjects.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <button className={buttonClass} disabled={busy}>
            <Search className="h-4 w-4" aria-hidden /> Search
          </button>
        </form>
      </Card>

      {busy && <Loading label="Searching" />}
      {!busy && hits && hits.length === 0 && (
        <Card className="mt-6">
          <EmptyState icon={Search} title="Nothing relevant found">
            Your uploaded materials do not appear to cover this.
          </EmptyState>
        </Card>
      )}
      {!busy &&
        hits?.map((hit) => (
          <Card key={hit.chunk_id} className="mt-4">
            <p className="text-xs text-slate-500">
              <a
                href={`/api/documents/${hit.document_id}/file${hit.page ? `#page=${hit.page}` : ""}`}
                target="_blank"
                rel="noreferrer"
                className="font-medium text-indigo-700 hover:underline"
              >
                {hit.filename}
                {hit.page && `, page ${hit.page}`}
              </a>
              {" · "}
              {DOC_TYPE_LABELS[hit.doc_type]}
              {hit.year && ` · ${hit.year}`}
            </p>
            <p className="mt-2 text-sm whitespace-pre-wrap">{hit.text}</p>
          </Card>
        ))}
    </>
  );
}
