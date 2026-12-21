"use client";

import { useState } from "react";

import { BrainCircuit, LoaderCircle } from "lucide-react";

import { evidence } from "./finance-evidence";

type Report = Awaited<ReturnType<typeof evidence>>;

type Policy = {
  answer: string;
  citations: {
    source: string;
    quote: string;
  }[];
};

function money(value: string | null) {

  if (value === null) return "Unavailable";

  return new Intl.NumberFormat("en-AE", {
    style: "currency",
    currency: "AED",
    minimumFractionDigits: 2,
  }).format(Number(value));
}

export default function Investigation(
  { id }: { id: string }
) {

  const [facts, setFacts] =
    useState<Report | null>(null);

  const [policy, setPolicy] =
    useState<Policy | null>(null);

  const [message, setMessage] = useState("");

  const [busy, setBusy] = useState(false);

  async function run() {

    setBusy(true);

    setMessage("");

    setPolicy(null);

    setFacts(null);

    try {

      const result = await evidence(id);

      if ("error" in result) {

        setMessage(result.error);

        return;
      }

      setFacts(result);

      const response = await fetch(
        "/api/knowledge?action=ask",
        {
          method: "POST",

          headers: {
            "Content-Type": "application/json",
          },

          body: JSON.stringify({
            query:
              "What must happen to unusual transactions before payment authorization?",
            department: "Finance",
          }),
        }
      );

      if (!response.ok) {

        setMessage(
          "Policy lookup failed. HTTP " +
          response.status
        );

        return;
      }

      const data = await response.json();

      if (
        data.status === "citations_verified" &&
        Array.isArray(data.citations) &&
        data.citations.length > 0
      ) {

        setPolicy(data);

      } else {

        setMessage(
          "No verified policy quotation. Refer to Finance."
        );
      }

    } catch {

      setMessage(
        "Request failed. Check the backend and Ollama."
      );

    } finally {

      setBusy(false);
    }
  }

  return (

    <section className="space-y-4">

      <button
        type="button"
        disabled={busy}
        onClick={run}
        className="flex items-center gap-2 rounded-xl bg-cyan-400 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-cyan-300 disabled:opacity-50"
      >

        {busy ? (
          <LoaderCircle
            size={18}
            className="animate-spin"
          />
        ) : (
          <BrainCircuit size={18} />
        )}

        {busy
          ? "Checking records and policy..."
          : "Investigate with AI"}

      </button>

      {facts && !("error" in facts) && (

        <div className="space-y-5 rounded-xl border border-slate-700 bg-[#080f1b] p-5">

          <div className="flex flex-wrap items-center justify-between gap-3">

            <h3 className="font-semibold text-white">
              Financial Investigation Report
            </h3>

            <span className="rounded-full bg-amber-500/10 px-3 py-1 text-xs text-amber-400">
              Human review required
            </span>

          </div>

          <p className="text-sm text-slate-400">
            Transaction {id} · Vendor {facts.vendor} · {facts.date}
          </p>

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

            <div className="rounded-xl bg-[#111c2d] p-4">

              <p className="text-xs text-slate-400">
                Transaction value
              </p>

              <p className="mt-3 text-lg font-bold text-white">
                {money(facts.amount)}
              </p>

            </div>

            <div className="rounded-xl bg-[#111c2d] p-4">

              <p className="text-xs text-slate-400">
                Historical transactions
              </p>

              <p className="mt-3 text-lg font-bold text-cyan-400">
                {facts.count}
              </p>

            </div>

            <div className="rounded-xl bg-[#111c2d] p-4">

              <p className="text-xs text-slate-400">
                Vendor median
              </p>

              <p className="mt-3 text-lg font-bold text-emerald-400">
                {money(facts.median)}
              </p>

            </div>

            <div className="rounded-xl bg-[#111c2d] p-4">

              <p className="text-xs text-slate-400">
                Historical maximum
              </p>

              <p className="mt-3 text-lg font-bold text-violet-400">
                {money(facts.maximum)}
              </p>

            </div>

          </div>

          {facts.multiple && (

            <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-4">

              <p className="text-sm font-semibold text-amber-400">
                Spending deviation
              </p>

              <p className="mt-2 text-sm leading-6 text-slate-300">
                This transaction is{" "}
                <strong className="text-amber-300">
                  {facts.multiple} times
                </strong>{" "}
                the historical median expense for this vendor.
                The calculation uses {facts.count} earlier transactions.
              </p>

            </div>

          )}

          <div className="space-y-2 text-sm text-slate-300">

            <h4 className="font-semibold text-white">
              Recommended review checklist
            </h4>

            <ul className="list-disc space-y-2 pl-5">

              <li>Verify the original supplier invoice.</li>

              <li>Match the transaction to its purchase order.</li>

              <li>Confirm the business justification.</li>

              <li>Check the applicable approval authority.</li>

            </ul>

          </div>

        </div>

      )}

      {policy && (

        <div className="space-y-4 rounded-xl border border-cyan-500/25 bg-cyan-500/5 p-5">

          <h3 className="flex items-center gap-2 font-semibold text-cyan-300">

            <BrainCircuit size={20} />

            AI Financial Policy Guidance

          </h3>

          <p className="whitespace-pre-wrap text-sm leading-7 text-slate-200">

            {policy.answer}

          </p>

          <h4 className="text-sm font-semibold text-white">
            Supporting evidence
          </h4>

          {policy.citations.map((citation, index) => (

            <blockquote
              key={index}
              className="rounded-lg border-l-2 border-cyan-400 bg-[#080f1b] p-4 text-sm text-slate-300"
            >

              <p>{citation.quote}</p>

              <p className="mt-3 text-xs font-semibold text-cyan-400">
                Source · {citation.source}
              </p>

            </blockquote>

          ))}

          <p className="text-xs text-slate-400">
            Review the source quotations before taking action.
            No payment decision has been made automatically.
          </p>

        </div>

      )}

      {message && (

        <p
          role="status"
          className="rounded-xl bg-amber-500/10 p-4 text-sm text-amber-300"
        >
          {message}
        </p>

      )}

    </section>
  );
}
