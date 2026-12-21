"use client";

import { CalendarDays } from "lucide-react";
import Link from "next/link";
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
import { type Subject, api } from "@/lib/api";
import { useApi } from "@/lib/use-api";

interface PlanTopic {
  topic_id: string;
  name: string;
  unit: string;
  priority: string;
  done: boolean;
  difficulty: number;
}

interface Block {
  kind: "study" | "revision" | "mock";
  topic_id: string | null;
  title: string;
  minutes: number;
}

interface Plan {
  id: string | null;
  exam_date: string | null;
  daily_hours: number | null;
  topics: PlanTopic[];
  days: { date: string; blocks: Block[] }[];
  not_scheduled: string[];
  warnings: string[];
}

const KIND = {
  study: ["Study", "border-l-indigo-600"],
  revision: ["Revise", "border-l-indigo-300"],
  mock: ["Practice", "border-l-slate-400"],
};

/** YYYY-MM-DD in local time, `offset` days from today. */
function isoDate(offset: number) {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function dayLabel(date: string) {
  return new Date(`${date}T00:00`).toLocaleDateString(undefined, {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
}

function SubjectPlan({ subjectId }: { subjectId: string }) {
  const { data, error, reload } = useApi<Plan>(`/study-plans?subject_id=${subjectId}`);
  const [examDate, setExamDate] = useState<string>();
  const [hours, setHours] = useState<string>();
  const [actionError, setActionError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setActionError(undefined);
    try {
      await action();
    } catch (e) {
      setActionError((e as Error).message);
    }
    setBusy(false);
    reload();
  }

  if (!data) return error ? <ErrorBanner message={error} /> : <Loading />;

  const date = examDate ?? data.exam_date ?? isoDate(7);
  const daily = hours ?? String(data.daily_hours ?? 3);
  const done = data.topics.filter((t) => t.done).length;

  function generate(event: FormEvent) {
    event.preventDefault();
    run(() =>
      api("/study-plans/generate", "POST", {
        subject_id: subjectId,
        exam_date: date,
        daily_hours: Number(daily),
      }),
    );
  }

  const update = (topicId: string, change: { done?: boolean; difficulty?: number }) =>
    run(() => api(`/study-plans/${data.id}/progress`, "PATCH", { topic_id: topicId, ...change }));

  return (
    <>
      <ErrorBanner message={actionError} />
      <Card>
        <form onSubmit={generate} className="flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="mb-1 block text-slate-500">Exam date</span>
            <input
              type="date"
              className={inputClass}
              min={isoDate(1)}
              max={isoDate(180)}
              value={date}
              onChange={(e) => setExamDate(e.target.value)}
              required
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-slate-500">Hours per day</span>
            <input
              type="number"
              className={`${inputClass} w-28`}
              min={0.5}
              max={16}
              step={0.5}
              value={daily}
              onChange={(e) => setHours(e.target.value)}
              required
            />
          </label>
          <button className={buttonClass} disabled={busy || data.topics.length === 0}>
            {data.id ? "Regenerate plan" : "Create plan"}
          </button>
        </form>
      </Card>

      {data.warnings.length > 0 && (
        <ul className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          {data.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}

      {data.id && data.topics.length > 0 && (
        <Card className="mt-6">
          <h2 className="font-medium">Your topics</h2>
          <p className="text-sm text-slate-500">
            {done} of {data.topics.length} done. The timetable updates as you go.
          </p>
          <div className="mt-2 h-2 rounded bg-slate-100">
            <div
              className="h-2 rounded bg-indigo-600"
              style={{ width: `${(100 * done) / data.topics.length}%` }}
            />
          </div>
          <ul className="mt-3 divide-y divide-slate-100">
            {data.topics.map((t) => (
              <li key={t.topic_id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
                <label className="flex min-w-48 flex-1 items-center gap-2">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-indigo-600"
                    checked={t.done}
                    disabled={busy}
                    onChange={(e) => update(t.topic_id, { done: e.target.checked })}
                  />
                  <span>
                    <span className={t.done ? "text-slate-400 line-through" : ""}>{t.name}</span>
                    <span className="block text-xs text-slate-500">
                      {t.unit} · priority {t.priority.toLowerCase()}
                    </span>
                  </span>
                </label>
                <select
                  className={inputClass}
                  aria-label={`Difficulty of ${t.name}`}
                  value={t.difficulty}
                  disabled={busy}
                  onChange={(e) => update(t.topic_id, { difficulty: Number(e.target.value) })}
                >
                  <option value={1}>Easy for me</option>
                  <option value={2}>Average</option>
                  <option value={3}>Hard for me</option>
                </select>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {data.not_scheduled.length > 0 && (
        <p className="mt-4 text-sm text-red-700">
          Not enough time for: {data.not_scheduled.join(", ")}. Add hours or days to include them.
        </p>
      )}

      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {data.days.map((day, index) => (
          <Card key={day.date}>
            <h3 className="text-sm font-medium">
              Day {index + 1} · {dayLabel(day.date)}
            </h3>
            <ul className="mt-2 space-y-2">
              {day.blocks.map((b, i) => (
                <li key={i} className={`border-l-4 pl-2 text-sm ${KIND[b.kind][1]}`}>
                  {b.title}
                  <span className="block text-xs text-slate-500">
                    {KIND[b.kind][0]} · {b.minutes} min
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
    </>
  );
}

export default function PlannerPage() {
  const subjects = useApi<Subject[]>("/subjects");
  const [chosen, setChosen] = useState("");
  const subjectId = chosen || subjects.data?.[0]?.id;

  return (
    <>
      <PageHeader
        title="Study Planner"
        subtitle="A timetable built around your exam date and priorities."
      />
      <ErrorBanner message={subjects.error} />
      {!subjects.data && !subjects.error && <Loading />}
      {subjects.data?.length === 0 && (
        <Card>
          <EmptyState icon={CalendarDays} title="No subjects yet">
            Create a subject in the{" "}
            <Link href="/documents" className="text-indigo-700 underline">
              Library
            </Link>{" "}
            and add your syllabus and past papers.
          </EmptyState>
        </Card>
      )}
      {subjectId && (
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
          </select>
          <SubjectPlan key={subjectId} subjectId={subjectId} />
        </>
      )}
    </>
  );
}
