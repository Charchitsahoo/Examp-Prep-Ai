"use client";

import type { Course, Question } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { ErrorBanner, Loading } from "./ui";

const UNVERIFIED = "Not found word for word on the page. Check it against the PDF.";

function Unverified() {
  return (
    <span title={UNVERIFIED} className="ml-2 rounded bg-amber-100 px-1.5 text-xs text-amber-800">
      Check wording
    </span>
  );
}

export function Questions({ documentId }: { documentId: string }) {
  const { data, error } = useApi<Question[]>(`/documents/${documentId}/questions`);
  if (error) return <ErrorBanner message={error} />;
  if (!data) return <Loading />;
  if (data.length === 0) return <p className="text-sm text-slate-500">No questions extracted.</p>;
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {data.map((q) => (
        <li key={q.id} className={`py-3 ${q.parent_id ? "pl-6" : ""}`}>
          <p>
            <span className="mr-2 font-semibold">{q.number}</span>
            {q.text}
            {!q.verified && <Unverified />}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {[
              q.marks !== null && `${q.marks} marks`,
              q.question_type.replace("_", " "),
              q.section,
              q.page !== null && `page ${q.page}`,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </li>
      ))}
    </ul>
  );
}

export function Syllabus({ documentId }: { documentId: string }) {
  const { data, error } = useApi<Course[]>(`/documents/${documentId}/syllabus`);
  if (error) return <ErrorBanner message={error} />;
  if (!data) return <Loading />;
  if (data.length === 0) return <p className="text-sm text-slate-500">No syllabus extracted.</p>;
  return data.map((course) => (
    <section key={course.id} className="mb-6 text-sm">
      <h3 className="text-base font-semibold">
        {course.name}
        {course.code && <span className="ml-2 text-slate-500">{course.code}</span>}
      </h3>
      {course.objectives.length > 0 && (
        <>
          <h4 className="mt-2 font-medium">Learning objectives</h4>
          <ul className="list-disc pl-5 text-slate-600">
            {course.objectives.map((objective) => (
              <li key={objective}>{objective}</li>
            ))}
          </ul>
        </>
      )}
      {course.units.map((unit) => (
        <div key={unit.id} className="mt-3">
          <h4 className="font-medium">
            {unit.number && `Unit ${unit.number}: `}
            {unit.title}
            {unit.marks !== null && <span className="ml-2 text-slate-500">{unit.marks} marks</span>}
          </h4>
          <ul className="list-disc pl-5">
            {unit.topics.map((topic) => (
              <li key={topic.id}>
                {topic.name}
                {!topic.verified && <Unverified />}
                {topic.subtopics.length > 0 && (
                  <span className="text-slate-500"> — {topic.subtopics.join(", ")}</span>
                )}
                {topic.page !== null && (
                  <span className="text-xs text-slate-400"> p.{topic.page}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  ));
}
