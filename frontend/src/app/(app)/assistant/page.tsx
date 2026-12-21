"use client";

import { MessageSquare, Send, Trash2 } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  Card,
  EmptyState,
  ErrorBanner,
  Loading,
  PageHeader,
  buttonClass,
  inputClass,
} from "@/components/ui";
import { type ChatMessage, type Citation, type Subject, api } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const SUGGESTIONS = [
  "Which topics should I prepare first?",
  "What is the marks weightage of each unit?",
  "Which questions were asked more than once?",
];

function sourceUrl(c: Citation) {
  return `/api/documents/${c.document_id}/file${c.page ? `#page=${c.page}` : ""}`;
}

/** The answer is plain text; only its [n] markers become links. */
function Answer({ message }: { message: ChatMessage }) {
  return (
    <p className="text-sm whitespace-pre-wrap">
      {message.content.split(/(\[\d+\])/).map((part, index) => {
        const citation = message.citations.find((c) => part === `[${c.number}]`);
        return citation ? (
          <a
            key={index}
            href={sourceUrl(citation)}
            target="_blank"
            rel="noreferrer"
            title={citation.snippet}
            className="font-medium text-indigo-700 hover:underline"
          >
            {part}
          </a>
        ) : (
          part
        );
      })}
    </p>
  );
}

function Message({ message }: { message: ChatMessage }) {
  if (message.role === "user") {
    return (
      <div className="ml-auto w-fit max-w-[85%] rounded-xl bg-indigo-600 px-4 py-2 text-sm whitespace-pre-wrap text-white">
        {message.content}
      </div>
    );
  }
  return (
    <Card>
      <Answer message={message} />
      {message.citations.length > 0 && (
        <ul className="mt-3 border-t border-slate-100 pt-2 text-xs text-slate-500">
          {message.citations.map((c) => (
            <li key={c.number}>
              [{c.number}]{" "}
              <a
                href={sourceUrl(c)}
                target="_blank"
                rel="noreferrer"
                className="text-indigo-700 hover:underline"
              >
                {c.filename}
                {c.page && `, page ${c.page}`}
              </a>
              {c.year && ` (${c.year})`}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Conversation({ subjectId }: { subjectId: string }) {
  const path = `/chat${subjectId ? `?subject_id=${subjectId}` : ""}`;
  const { data, error, reload } = useApi<ChatMessage[]>(path);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState<string>();
  const [actionError, setActionError] = useState<string>();
  const end = useRef<HTMLDivElement>(null);

  const count = data?.length;
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [count, sending]);

  async function send(text: string) {
    setSending(text);
    setDraft("");
    setActionError(undefined);
    try {
      await api("/chat", "POST", { message: text, subject_id: subjectId || null });
    } catch (e) {
      setActionError((e as Error).message);
      setDraft(text);
    }
    setSending(undefined);
    reload();
  }

  async function clear() {
    if (!window.confirm("Delete this conversation?")) return;
    try {
      await api(path, "DELETE");
    } catch (e) {
      setActionError((e as Error).message);
    }
    reload();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!sending && draft.trim().length >= 2) send(draft.trim());
  }

  return (
    <>
      <ErrorBanner message={actionError ?? error} />
      {!data && !error && <Loading />}
      {data?.length === 0 && !sending && (
        <Card>
          <EmptyState icon={MessageSquare} title="Ask about your materials">
            Answers come only from your uploaded documents, with the file and page.
            <span className="mt-3 flex flex-col items-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} className="text-indigo-700 hover:underline" onClick={() => send(s)}>
                  {s}
                </button>
              ))}
            </span>
          </EmptyState>
        </Card>
      )}
      <div className="space-y-4" aria-live="polite">
        {data?.map((m) => (
          <Message key={m.id} message={m} />
        ))}
        {sending && (
          <>
            <div className="ml-auto w-fit max-w-[85%] rounded-xl bg-indigo-600 px-4 py-2 text-sm text-white">
              {sending}
            </div>
            <Loading label="Reading your materials" />
          </>
        )}
      </div>
      <div ref={end} />
      <form onSubmit={submit} className="sticky bottom-0 mt-4 flex gap-2 bg-slate-50 py-3">
        <input
          className={`${inputClass} min-w-0 flex-1`}
          placeholder="Ask a question about your subject"
          aria-label="Your question"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          maxLength={2000}
        />
        <button className={buttonClass} disabled={!!sending || draft.trim().length < 2}>
          <Send className="h-4 w-4" aria-hidden /> Send
        </button>
        {!!data?.length && (
          <button
            type="button"
            onClick={clear}
            aria-label="Delete conversation"
            className="rounded-lg border border-slate-300 px-3 text-slate-500 hover:text-red-600"
          >
            <Trash2 className="h-4 w-4" aria-hidden />
          </button>
        )}
      </form>
    </>
  );
}

export default function AssistantPage() {
  const subjects = useApi<Subject[]>("/subjects");
  const [chosen, setChosen] = useState<string>();
  const subjectId = chosen ?? subjects.data?.[0]?.id ?? "";

  return (
    <>
      <PageHeader title="Study Assistant" subtitle="Answers grounded in your own documents." />
      <ErrorBanner message={subjects.error} />
      {!subjects.data && !subjects.error ? (
        <Loading />
      ) : (
        <>
          <select
            className={`${inputClass} mb-4`}
            aria-label="Subject"
            value={subjectId}
            onChange={(e) => setChosen(e.target.value)}
          >
            {subjects.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
            <option value="">All documents (no subject)</option>
          </select>
          <Conversation key={subjectId} subjectId={subjectId} />
        </>
      )}
    </>
  );
}
