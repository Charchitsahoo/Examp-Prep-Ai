import type { AnalysisResult, Evidence, TopicRow } from "@/lib/analysis";
import { Card } from "./ui";

// Priority is always written out; the tint only reinforces it (one hue, light to dark).
const PRIORITY_STYLE = {
  "Very High": "bg-indigo-700 text-white",
  High: "bg-indigo-500 text-white",
  Medium: "bg-indigo-200 text-indigo-900",
  Low: "bg-indigo-50 text-indigo-900",
  "Not yet asked": "bg-slate-100 text-slate-600",
};

function Priority({ value }: { value: TopicRow["priority"] }) {
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs whitespace-nowrap ${PRIORITY_STYLE[value]}`}>
      {value}
    </span>
  );
}

function Bar({ percent, label }: { percent: number; label: string }) {
  return (
    <div className="flex items-center gap-2" title={label}>
      <div className="h-2 w-full min-w-16 rounded-r bg-slate-100">
        <div className="h-2 rounded-r bg-indigo-600" style={{ width: `${percent}%` }} />
      </div>
      <span className="w-10 shrink-0 text-right text-xs tabular-nums">{Math.round(percent)}</span>
    </div>
  );
}

function Source({ item }: { item: Evidence }) {
  return (
    <li className="py-1">
      <a
        href={`/api/documents/${item.document_id}/file${item.page ? `#page=${item.page}` : ""}`}
        target="_blank"
        rel="noreferrer"
        className="font-medium text-indigo-700 hover:underline"
      >
        {item.year ?? item.filename}, Q{item.number}
        {item.page && `, p.${item.page}`}
      </a>
      {item.marks !== null && <span className="text-slate-500"> · {item.marks} marks</span>}
      <span className="block text-slate-700">{item.text}</span>
    </li>
  );
}

function Topics({ topics }: { topics: TopicRow[] }) {
  return (
    <Card className="mt-6">
      <h2 className="font-medium">Topics by priority</h2>
      <p className="text-xs text-slate-500">Open a topic to see the questions behind its score.</p>
      <div className="mt-3 divide-y divide-slate-100">
        {topics.map((t) => (
          <details key={t.topic_id} className="py-2">
            <summary className="grid cursor-pointer grid-cols-[1fr_auto] items-center gap-3 text-sm sm:grid-cols-[1fr_6rem_10rem]">
              <span>
                <span className="font-medium">{t.name}</span>
                <span className="block text-xs text-slate-500">{t.unit}</span>
              </span>
              <span>
                <Priority value={t.priority} />
              </span>
              <span className="col-span-2 sm:col-span-1">
                <Bar percent={t.score} label={`Priority score ${t.score} of 100`} />
              </span>
            </summary>
            <div className="mt-2 rounded-lg bg-slate-50 p-3 text-sm">
              <p>{t.explanation}</p>
              {t.appearances > 0 && (
                <p className="text-xs text-slate-500">{t.variations} distinct variation(s).</p>
              )}
              <ul className="mt-2">
                {t.evidence.map((item) => (
                  <Source key={item.question_id} item={item} />
                ))}
              </ul>
            </div>
          </details>
        ))}
      </div>
    </Card>
  );
}

function Units({ result }: { result: AnalysisResult }) {
  const most = Math.max(1, ...result.units.flatMap((u) => Object.values(u.marks_by_year)));
  return (
    <Card className="mt-6 overflow-x-auto">
      <h2 className="font-medium">Units and marks by year</h2>
      <table className="mt-3 w-full min-w-[520px] text-sm">
        <thead className="text-left text-xs text-slate-500">
          <tr>
            <th className="py-1 pr-3 font-medium">Unit</th>
            <th className="pr-3 font-medium">Priority</th>
            <th className="w-40 pr-3 font-medium">Share of marks (%)</th>
            {result.years.map((year) => (
              <th key={year} className="px-1 text-center font-medium">
                {year}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.units.map((unit) => (
            <tr key={unit.unit_id} className="border-t border-slate-100">
              <td className="py-2 pr-3">{unit.name}</td>
              <td className="pr-3">
                <Priority value={unit.priority} />
              </td>
              <td className="pr-3">
                <Bar percent={unit.marks_share} label={`${unit.total_marks} marks in total`} />
              </td>
              {result.years.map((year) => {
                const marks = unit.marks_by_year[year] ?? 0;
                const strength = marks / most;
                return (
                  <td
                    key={year}
                    title={`${unit.name}, ${year}: ${marks} marks`}
                    className={`border-2 border-white px-2 text-center tabular-nums ${
                      strength > 0.55 ? "text-white" : "text-slate-800"
                    }`}
                    style={{ backgroundColor: `rgb(79 70 229 / ${marks ? 0.12 + strength * 0.88 : 0})` }}
                  >
                    {marks}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

export function AnalysisView({ result }: { result: AnalysisResult }) {
  const tiles = [
    ["Papers analysed", result.papers],
    ["Questions", result.questions],
    ["Repeated questions", result.repeated.length],
    ["Topics asked", result.topics.filter((t) => t.appearances).length + "/" + result.topics.length],
  ];
  const weights = Object.entries(result.weights)
    .map(([name, value]) => `${name} ${value}`)
    .join(", ");

  return (
    <>
      <div className="mt-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {tiles.map(([label, value]) => (
          <Card key={label}>
            <p className="text-2xl font-semibold">{value}</p>
            <p className="text-sm text-slate-500">{label}</p>
          </Card>
        ))}
      </div>

      <Topics topics={result.topics} />
      <Units result={result} />

      <Card className="mt-6">
        <h2 className="font-medium">Repeated questions</h2>
        {result.repeated.length === 0 && (
          <p className="mt-2 text-sm text-slate-500">No question appears in more than one paper.</p>
        )}
        {result.repeated.map((group) => (
          <details key={group.occurrences[0].question_id} className="mt-2 text-sm">
            <summary className="cursor-pointer">
              {group.text} <span className="text-slate-500">· in {group.papers} papers</span>
            </summary>
            <ul className="mt-1 pl-4">
              {group.occurrences.map((item) => (
                <Source key={item.question_id} item={item} />
              ))}
            </ul>
          </details>
        ))}
      </Card>

      {result.unmapped.length > 0 && (
        <Card className="mt-6">
          <details>
            <summary className="cursor-pointer text-sm font-medium">
              {result.unmapped.length} question(s) matched no syllabus topic
            </summary>
            <ul className="mt-2 text-sm">
              {result.unmapped.map((item) => (
                <Source key={item.question_id} item={item} />
              ))}
            </ul>
          </details>
        </Card>
      )}

      <p className="mt-6 text-xs text-slate-500">
        Numbers are calculated from the extracted questions. Topics were matched by{" "}
        {result.method}. Score weights: {weights}. A question on several topics shares its marks
        between them. Past frequency does not guarantee what will be asked next.
      </p>
    </>
  );
}
