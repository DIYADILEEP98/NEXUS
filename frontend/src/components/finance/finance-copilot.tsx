"use client";

import { useState } from "react";
import { askFinance } from "./copilot-action";

type Values = {
  revenue: number;
  expenses: number;
  surplus: number;
  margin: number | null;
};

type Answer = {
  question: string;
  model: string;
  period: string;
  source: string;
  explanation: string;
  latency_ms: number;
  baseline: Values;
  result: Values & {
    assumption: string;
    change: number;
  };
};

const examples = [
  "What is our projected operating surplus for Q1 2027?",
  "What happens if revenue decreases by 10%?",
  "What happens if expenses increase by 10%?",
];

const fields = [
  "revenue",
  "expenses",
  "surplus",
  "margin",
] as const;

const money = (n: number) =>
  "AED " + Number(n).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

const show = (v: Values, k: keyof Values) =>
  k === "margin"
    ? v.margin == null
      ? "Undefined"
      : Number(v.margin).toFixed(2) + "%"
    : money(v[k]);

export default function FinanceCopilot() {

  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<Answer[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [index, setIndex] = useState(0);

  const a = history[index];

  async function ask(q: string) {

    if (busy) return;

    setBusy(true);
    setQuestion(q);
    setError("");

    try {
      const reply = await askFinance(q);

      if (reply.error) {
        setError(reply.error);
      } else {
        setHistory(old =>
          [reply.data, ...old].slice(0, 10)
        );

        setIndex(0);
        setQuestion("");
      }
    } catch {
      setError("Request failed. Check your connection.");
    } finally {
      setBusy(false);
    }
  }

  function download() {

    const url = URL.createObjectURL(
      new Blob(
        [JSON.stringify(a, null, 2)],
        { type: "application/json" }
      )
    );

    const link = document.createElement("a");

    link.href = url;
    link.download = "NEXUS-scenario.json";
    link.click();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const btn =
    "rounded-lg border border-slate-600 px-3 py-2 " +
    "text-sm hover:border-cyan-400 disabled:opacity-50";

  return (
    <section className="mt-8 space-y-5 rounded-2xl border border-cyan-900 bg-[#121d2e] p-6 text-slate-100">

      <div className="flex flex-wrap items-center justify-between gap-3">

        <div>
          <h2 className="text-2xl font-bold">
            AI Financial Copilot
          </h2>

          <p className="mt-2 text-sm text-slate-400">
            Intelligent financial forecasting and scenario analysis
          </p>
        </div>

        <span className="rounded-full bg-cyan-500/10 px-4 py-2 text-xs font-semibold text-cyan-300">
          Qwen3 · Local AI
        </span>

      </div>

      <p className="text-sm text-slate-300">
        Q1 2027 · Synthetic financial data · Ask one independent question at a time.
      </p>

      <div className="flex flex-wrap gap-2">
        {examples.map(q => (
          <button
            key={q}
            type="button"
            disabled={busy}
            className={btn}
            onClick={() => ask(q)}
          >
            {q}
          </button>
        ))}
      </div>

      <form
        className="flex flex-wrap gap-3"
        onSubmit={e => {
          e.preventDefault();
          void ask(question);
        }}
      >
        <input
          aria-label="Financial question"
          disabled={busy}
          value={question}
          onChange={e => setQuestion(e.target.value)}
          maxLength={500}
          placeholder="What happens if expenses decrease by 15%?"
          className="min-w-0 flex-1 rounded-xl border border-slate-600 bg-[#09111e] p-4 outline-none focus:border-cyan-400"
        />

        <button
          disabled={busy || question.trim().length < 5}
          className="rounded-xl bg-cyan-400 px-6 py-3 font-bold text-slate-950 hover:bg-cyan-300 disabled:opacity-50"
        >
          {busy ? "Analysing..." : "Ask Copilot"}
        </button>
      </form>

      {busy && (
        <div
          role="status"
          className="animate-pulse rounded-xl bg-slate-900 p-5 text-cyan-300"
        >
          Interpreting your question and calculating financial impact...
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-800 bg-rose-500/10 p-4 text-rose-300"
        >
          {error}
        </div>
      )}

      {history.length > 0 && (
        <div className="flex flex-wrap gap-3">

          <select
            aria-label="Recent questions"
            className="min-w-0 flex-1 rounded-lg bg-slate-900 p-3"
            disabled={busy}
            value={index}
            onChange={e => {
              setIndex(Number(e.target.value));
              setError("");
            }}
          >
            {history.map((item, i) => (
              <option key={i} value={i}>
                {i + 1}. {item.question}
              </option>
            ))}
          </select>

          <button
            type="button"
            className={btn}
            disabled={busy}
            onClick={() => {
              setHistory([]);
              setIndex(0);
              setError("");
              setQuestion("");
            }}
          >
            Clear history
          </button>

        </div>
      )}

      {a && !busy && !error && (
        <article
          aria-live="polite"
          className="space-y-5 rounded-xl border border-slate-700 bg-[#09111e] p-6"
        >

          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-lg font-semibold text-white">
              Financial Analysis
            </h3>

            <span className="rounded-full bg-emerald-500/10 px-3 py-1 text-xs text-emerald-400">
              Calculated with Python Decimal
            </span>
          </div>

          <h3 className="break-words text-lg font-semibold">
            {a.question}
          </h3>

          <p className="text-cyan-300">
            {a.period} · {a.result.assumption}
          </p>

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

            <div className="rounded-xl bg-[#121d2e] p-4">
              <p className="text-sm text-slate-400">
                Revenue
              </p>
              <p className="mt-3 text-xl font-bold text-cyan-400">
                {money(a.result.revenue)}
              </p>
            </div>

            <div className="rounded-xl bg-[#121d2e] p-4">
              <p className="text-sm text-slate-400">
                Expenses
              </p>
              <p className="mt-3 text-xl font-bold text-rose-400">
                {money(a.result.expenses)}
              </p>
            </div>

            <div className="rounded-xl bg-[#121d2e] p-4">
              <p className="text-sm text-slate-400">
                Operating Surplus
              </p>
              <p className="mt-3 text-xl font-bold text-emerald-400">
                {money(a.result.surplus)}
              </p>
            </div>

            <div className="rounded-xl bg-[#121d2e] p-4">
              <p className="text-sm text-slate-400">
                Operating Margin
              </p>
              <p className="mt-3 text-xl font-bold text-violet-400">
                {show(a.result, "margin")}
              </p>
            </div>

          </div>

          <div className={
            a.result.change < 0
              ? "rounded-xl border border-rose-900 bg-rose-500/5 p-5"
              : "rounded-xl border border-emerald-900 bg-emerald-500/5 p-5"
          }>

            <p className="text-sm text-slate-400">
              Change in operating surplus
            </p>

            <p className={
              "mt-2 text-2xl font-bold " +
              (a.result.change < 0
                ? "text-rose-400"
                : "text-emerald-400")
            }>
              {money(a.result.change)}
            </p>

            <p className="mt-3 text-sm text-slate-300">
              {a.explanation}
            </p>

          </div>

          <h4 className="font-semibold">
            Baseline vs Scenario
          </h4>

          <div className="overflow-x-auto">
            <table className="w-full whitespace-nowrap text-right text-sm tabular-nums">

              <thead>
                <tr className="text-slate-400">
                  <th className="py-3 text-left">
                    Financial metric
                  </th>
                  <th>Baseline</th>
                  <th>Scenario</th>
                </tr>
              </thead>

              <tbody>
                {fields.map(k => (
                  <tr
                    key={k}
                    className="border-t border-slate-700"
                  >
                    <th className="py-4 pr-3 text-left capitalize">
                      {k}
                    </th>

                    <td className="pl-4">
                      {show(a.baseline, k)}
                    </td>

                    <td className="pl-4 font-semibold text-cyan-300">
                      {show(a.result, k)}
                    </td>
                  </tr>
                ))}
              </tbody>

            </table>
          </div>

          <div className="flex flex-wrap gap-3 text-xs text-slate-400">

            <span className="rounded-lg bg-slate-800 px-3 py-2">
              {a.source}
            </span>

            <span className="rounded-lg bg-slate-800 px-3 py-2">
              Model · {a.model}
            </span>

            <span className="rounded-lg bg-slate-800 px-3 py-2">
              Latency · {a.latency_ms} ms
            </span>

          </div>

          <p className="text-sm text-amber-300">
            Check the interpreted assumption before using this
            projection. Human review is required.
          </p>

          <button
            type="button"
            className={btn}
            onClick={download}
          >
            Export Analysis JSON
          </button>

        </article>
      )}

    </section>
  );
}
