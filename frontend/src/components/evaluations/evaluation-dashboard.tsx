"use client";

import { useState } from "react";
import NexusShell from "@/components/nexus-shell";

type Row = {
  id: string;
  question: string;
  answer: string;
  error: string;
  passed: boolean;
  execution_success: boolean;
  latency_ms: number | null;
  model: string;
  status: string;
  expected_source: string;
  retrieval_hit: boolean | null;
  citation_supported: boolean | null;
  answer_match: boolean | null;
  correct_abstention: boolean | null;
};

type Run = {
  run_id: string;
  created_at: string;
  benchmark: string;
  indexed_document_count: number;
  results: Row[];
  summary: Record<string, number | null>;
};

const panel =
  "rounded-2xl border border-slate-800 bg-[#111c2d] p-5";

const btn =
  "rounded-lg border border-slate-600 px-3 py-2 hover:border-cyan-400";

const metrics = [
  ["Retrieval hit @5", "retrieval_hit_at_5_pct"],
  ["Answer match", "answer_match_pct"],
  ["Citation support", "citation_support_pct"],
  ["Correct abstention", "correct_abstention_pct"],
  ["Execution reliability", "execution_reliability_pct"],
];

function readReport(text: string): Run {
  const r: Run = JSON.parse(text.replace(/^\uFEFF/, ""));

  if (
    !r ||
    !/^\d{8}_\d{6}_\d{6}$/.test(r.run_id) ||
    !Number.isFinite(Date.parse(r.created_at)) ||
    typeof r.benchmark !== "string" ||
    !r.summary ||
    !Array.isArray(r.results) ||
    !r.results.length ||
    r.summary.total_tests !== r.results.length ||
    r.results.some(
      (x) =>
        !x ||
        typeof x.passed !== "boolean" ||
        [
          "id",
          "question",
          "answer",
          "error",
          "model",
          "status",
          "expected_source",
        ].some((k) => typeof x[k as keyof Row] !== "string") ||
        !(x.latency_ms === null || Number.isFinite(x.latency_ms))
    ) ||
    !Object.values(r.summary).every(
      (v) => v === null || Number.isFinite(v)
    )
  ) {
    throw Error("Select a valid rag_evaluation JSON report.");
  }

  return r;
}

function save(r: Run, csv: boolean) {
  const cell = (v: unknown) => {
    const s = String(v ?? "").replace(/^[\s]*[=+@-]/, "'$&");

    return '"' + s.replaceAll('"', '""') + '"';
  };

  const keys = Object.keys(r.results[0]) as (keyof Row)[];

  const content = csv
    ? [
        keys.map(cell).join(","),
        ...r.results.map((x) =>
          keys.map((k) => cell(x[k])).join(",")
        ),
      ].join("\r\n")
    : JSON.stringify(r, null, 2);

  const a = document.createElement("a");

  a.href = URL.createObjectURL(
    new Blob([content], {
      type: csv
        ? "text/csv;charset=utf-8"
        : "application/json",
    })
  );

  a.download =
    "rag_evaluation_" +
    r.run_id +
    (csv ? ".csv" : ".json");

  a.click();

  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export default function Evaluations() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [index, setIndex] = useState(0);
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState("");

  const r = runs[index];
  const s = r?.summary;
  const prev = runs[index + 1];

  const times =
    r?.results.flatMap((x) =>
      x.execution_success && x.latency_ms != null
        ? [x.latency_ms]
        : []
    ) ?? [];

  async function load(files: File[]) {
    if (!files.length) return;

    try {
      if (
        files.length > 30 ||
        files.some((f) => f.size > 2000000)
      ) {
        throw Error("Invalid file selection.");
      }

      const list = await Promise.all(
        files.map(async (f) => readReport(await f.text()))
      );

      list.sort(
        (a, b) =>
          Date.parse(b.created_at) -
          Date.parse(a.created_at)
      );

      setRuns(list);
      setIndex(0);
      setFailed(false);
      setError("");
    } catch {
      setError(
        "Choose up to 30 rag_evaluation_*.json files under 2 MB each."
      );
    }
  }

  return (
    <NexusShell current="/evaluations">
      <main className="mx-auto max-w-7xl space-y-5 p-6 lg:p-10">

        <h1 className="text-3xl font-bold">
          AI Evaluations
        </h1>

        <p className="text-slate-400">
          Select benchmark JSON files together to compare runs.
          Reports stay in this browser tab.
        </p>

        <input
          type="file"
          multiple
          accept=".json"
          aria-label="Benchmark reports"
          className="max-w-full file:mr-3 file:rounded-lg file:bg-cyan-400 file:px-4 file:py-3 file:text-slate-950"
          onChange={(e) => {
            void load(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />

        {error && (
          <p role="alert" className="text-red-400">
            {error}
          </p>
        )}

        {r && (
          <>
            <div className="flex flex-wrap gap-3">

              <select
                aria-label="Selected benchmark"
                className="rounded-lg bg-slate-800 p-3"
                value={index}
                onChange={(e) =>
                  setIndex(Number(e.target.value))
                }
              >
                {runs.map((run, i) => (
                  <option key={i} value={i}>
                    {new Date(run.created_at).toLocaleString()}
                    {" "}· {run.summary.overall_pass_pct}%
                  </option>
                ))}
              </select>

              <button
                className={btn}
                onClick={() => save(r, true)}
              >
                Export CSV
              </button>

              <button
                className={btn}
                onClick={() => save(r, false)}
              >
                Export JSON
              </button>

            </div>

            <p className="text-sm text-slate-400">
              {r.benchmark} · {String(r.indexed_document_count)}
              {" "}documents ·{" "}
              {Array.from(
                new Set(r.results.map((x) => x.model))
              ).join(", ")}
            </p>

            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

              {Object.entries({
                "Pass rate": s.overall_pass_pct + "%",
                "Tests passed":
                  s.passed + " / " + s.total_tests,
                "Mean latency":
                  (s.mean_latency_ms ?? "-") + " ms",
                "P95 latency":
                  (s.p95_latency_ms ?? "-") + " ms",
              }).map(([key, v]) => (

                <div key={key} className={panel}>
                  <p className="text-slate-400">{key}</p>

                  <p className="mt-3 text-2xl font-bold">
                    {v}
                  </p>
                </div>

              ))}

            </div>

            <div className="grid gap-4 lg:grid-cols-2">

              <section className={panel}>

                <h2 className="font-bold">
                  Quality checks
                </h2>

                {metrics.map(([label, key]) => (
                  <div key={key} className="mt-4">

                    <p className="flex justify-between">
                      {label}

                      <span>
                        {s[key] == null
                          ? "-"
                          : s[key] + "%"}
                      </span>
                    </p>

                    <progress
                      className="w-full accent-cyan-400"
                      aria-label={label}
                      max={100}
                      value={s[key] ?? 0}
                    />

                  </div>
                ))}

              </section>

              <section className={panel}>

                <h2 className="font-bold">
                  Answer time · successful requests
                </h2>

                {[0, 1000, 1500, 2000, 3000].map(
                  (low, i, a) => {

                    const high = a[i + 1] ?? Infinity;

                    const n = times.filter(
                      (t) => t >= low && t < high
                    ).length;

                    const label =
                      high === Infinity
                        ? "3 s or more"
                        : low / 1000 +
                          " to <" +
                          high / 1000 +
                          " s";

                    return (
                      <div className="mt-4" key={low}>

                        <p className="flex justify-between">
                          {label}
                          <span>{n}</span>
                        </p>

                        <progress
                          className="w-full accent-emerald-400"
                          aria-label={label}
                          max={times.length || 1}
                          value={n}
                        />

                      </div>
                    );
                  }
                )}

              </section>

            </div>

            <section className={panel}>

              <h2 className="text-xl font-bold">
                Question review
              </h2>

              <p className="my-2 text-sm text-slate-400">
                {prev
                  ? "Earlier answers appear below matching questions. Check corpus and model changes before comparing."
                  : "Load an earlier run alongside this one to compare answers."}
              </p>

              <label>
                <input
                  type="checkbox"
                  checked={failed}
                  onChange={(e) =>
                    setFailed(e.target.checked)
                  }
                />
                {" "}Failed only ({s.failed})
              </label>

              {failed && s.failed === 0 && (
                <p>No failed cases.</p>
              )}

              {r.results
                .filter((x) => !failed || !x.passed)
                .map((x) => {

                  const old =
                    prev?.benchmark === r.benchmark
                      ? prev.results.find(
                          (y) =>
                            y.id === x.id &&
                            y.question === x.question
                        )
                      : undefined;

                  const misses = Object.entries(x)
                    .filter(
                      ([k, v]) =>
                        v === false &&
                        !["passed", "unanswerable"].includes(k)
                    )
                    .map(([k]) => k);

                  return (
                    <details
                      key={x.id}
                      className="mt-3 border-t border-slate-700 py-3"
                    >

                      <summary className="cursor-pointer">

                        <strong
                          className={
                            x.passed
                              ? "text-emerald-400"
                              : "text-rose-400"
                          }
                        >
                          {x.passed ? "PASS" : "FAIL"}
                          {" "}{x.id}
                        </strong>

                        {" "}· {x.question}

                      </summary>

                      <p className="my-3 whitespace-pre-wrap break-words">
                        {x.error || x.answer}
                      </p>

                      <p className="text-sm text-slate-400">
                        {x.status} · {x.latency_ms ?? "-"} ms
                        {" "}· Expected source{" "}
                        {x.expected_source || "none"}
                      </p>

                      {misses.length > 0 && (
                        <p className="text-amber-400">
                          Failed checks · {misses.join(", ")}
                        </p>
                      )}

                      {old && (
                        <p className="mt-3 text-slate-300">
                          Earlier {old.passed ? "PASS" : "FAIL"}
                          {" "}· {old.error || old.answer}
                        </p>
                      )}

                    </details>
                  );
                })}

            </section>
          </>
        )}

      </main>
    </NexusShell>
  );
}
