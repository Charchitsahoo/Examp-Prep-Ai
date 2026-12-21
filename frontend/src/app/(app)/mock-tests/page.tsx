"use client";

import { ClipboardCheck, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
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
import { STATUS_LABELS, type Test, type TestSummary } from "@/lib/mock";
import { useApi } from "@/lib/use-api";

function NumberField({
  label,
  value,
  onChange,
  min,
  max,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
}) {
  return (
    <label className="text-sm">
      <span className="mb-1 block text-slate-500">{label}</span>
      <input
        type="number"
        className={`${inputClass} w-28`}
        min={min}
        max={max}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        required
      />
    </label>
  );
}

interface Section {
  title: string;
  count: number;
  marks: number;
}

function SubjectTests({ subjectId }: { subjectId: string }) {
  const router = useRouter();
  const { data, error, reload } = useApi<TestSummary[]>(`/mock-tests?subject_id=${subjectId}`);
  const [marks, setMarks] = useState(50);
  const [minutes, setMinutes] = useState(90);
  const [difficulty, setDifficulty] = useState("medium");
  const [sections, setSections] = useState<Section[]>([]);
  const [actionError, setActionError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function create(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setActionError(undefined);
    try {
      const test = await api<Test>("/mock-tests/generate", "POST", {
        subject_id: subjectId,
        total_marks: marks,
        duration_minutes: minutes,
        difficulty,
        sections,
      });
      router.push(`/mock-tests/${test.id}`);
    } catch (e) {
      setActionError((e as Error).message);
      setBusy(false);
    }
  }

  async function remove(test: TestSummary) {
    if (!window.confirm(`Delete this ${test.total_marks}-mark test and its answers?`)) return;
    try {
      await api(`/mock-tests/${test.id}`, "DELETE");
    } catch (e) {
      setActionError((e as Error).message);
    }
    reload();
  }

  const change = (index: number, value: Partial<Section>) =>
    setSections(sections.map((s, i) => (i === index ? { ...s, ...value } : s)));

  return (
    <>
      <ErrorBanner message={actionError ?? error} />
      <Card>
        <h2 className="font-medium">New test</h2>
        <form onSubmit={create}>
          <div className="mt-3 flex flex-wrap items-end gap-3">
            {sections.length === 0 && (
              <NumberField label="Total marks" value={marks} onChange={setMarks} min={5} max={200} />
            )}
            <NumberField label="Minutes" value={minutes} onChange={setMinutes} min={5} max={240} />
            <label className="text-sm">
              <span className="mb-1 block text-slate-500">Difficulty</span>
              <select
                className={inputClass}
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value)}
              >
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
            </label>
          </div>

          {sections.map((section, index) => (
            <div key={index} className="mt-3 flex flex-wrap items-end gap-3">
              <label className="text-sm">
                <span className="mb-1 block text-slate-500">Section name</span>
                <input
                  className={inputClass}
                  value={section.title}
                  onChange={(e) => change(index, { title: e.target.value })}
                  required
                  maxLength={100}
                />
              </label>
              <NumberField
                label="Questions"
                value={section.count}
                onChange={(count) => change(index, { count })}
                min={1}
                max={40}
              />
              <NumberField
                label="Marks each"
                value={section.marks}
                onChange={(value) => change(index, { marks: value })}
                min={1}
                max={50}
              />
              <button
                type="button"
                className="pb-2 text-sm text-slate-500 hover:text-red-600"
                onClick={() => setSections(sections.filter((_, i) => i !== index))}
              >
                Remove
              </button>
            </div>
          ))}
          <p className="mt-3 text-xs text-slate-500">
            {sections.length === 0
              ? "Sections follow the mix of marks in your latest past paper."
              : "Total marks come from your sections."}{" "}
            {sections.length < 6 && (
              <button
                type="button"
                className="text-indigo-700 underline"
                onClick={() =>
                  setSections([
                    ...sections,
                    { title: `Section ${"ABCDEF"[sections.length]}`, count: 5, marks: 5 },
                  ])
                }
              >
                {sections.length === 0 ? "Set sections myself" : "Add section"}
              </button>
            )}
          </p>
          <button className={`${buttonClass} mt-3`} disabled={busy}>
            Create test
          </button>
          {busy && <Loading label="Writing your paper" />}
        </form>
      </Card>

      {!data && !error && <Loading />}
      {data?.length === 0 && (
        <Card className="mt-6">
          <EmptyState icon={ClipboardCheck} title="No tests yet">
            Create one above. The timer starts only when you begin.
          </EmptyState>
        </Card>
      )}
      {data?.map((test) => (
        <Card key={test.id} className="mt-4 flex flex-wrap items-center gap-3">
          <Link href={`/mock-tests/${test.id}`} className="min-w-48 flex-1">
            <span className="font-medium text-indigo-700">
              {test.total_marks} marks · {test.duration_minutes} min · {test.difficulty}
            </span>
            <span className="block text-xs text-slate-500">
              {new Date(test.created_at).toLocaleString()}
            </span>
          </Link>
          <span className="text-sm text-slate-600">
            {test.status === "evaluated"
              ? `Scored ${test.score} / ${test.total_marks}`
              : STATUS_LABELS[test.status]}
          </span>
          <button
            aria-label="Delete test"
            className="text-slate-400 hover:text-red-600"
            onClick={() => remove(test)}
          >
            <Trash2 className="h-4 w-4" aria-hidden />
          </button>
        </Card>
      ))}
    </>
  );
}

export default function MockTestsPage() {
  const subjects = useApi<Subject[]>("/subjects");
  const [chosen, setChosen] = useState("");
  const subjectId = chosen || subjects.data?.[0]?.id;

  return (
    <>
      <PageHeader title="Mock Tests" subtitle="Practise under exam conditions and find weak topics." />
      <ErrorBanner message={subjects.error} />
      {!subjects.data && !subjects.error && <Loading />}
      {subjects.data?.length === 0 && (
        <Card>
          <EmptyState icon={ClipboardCheck} title="No subjects yet">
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
          <SubjectTests key={subjectId} subjectId={subjectId} />
        </>
      )}
    </>
  );
}
