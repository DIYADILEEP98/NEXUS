"use client";

import Investigation from "./investigation";

import { useEffect, useState } from "react";

import {
  ShieldAlert,
  BrainCircuit,
  TriangleAlert,
  Search,
  ChevronDown,
} from "lucide-react";

type AlertItem = {
  transaction_id: string;
  date: string;
  department: string;
  vendor: string;
  amount: number;
  historical_median: number;
  multiple: number;
  detection: string;
  priority: string;
  mad_score: number | null;
  forest_score: number | null;
  explanation: string;
};

type AlertResponse = {
  total_alerts: number;
  both_models: number;
  high_priority: number;
  items: AlertItem[];
};

function money(value: number) {
  return new Intl.NumberFormat("en-AE", {
    style: "currency",
    currency: "AED",
  }).format(value);
}

export default function AnomalyCenter() {

  const [data, setData] =
    useState<AlertResponse | null>(null);

  const [error, setError] = useState("");

  const [department, setDepartment] = useState("all");

  const [priority, setPriority] = useState("all");

  const [search, setSearch] = useState("");

  const [expanded, setExpanded] =
    useState<string | null>(null);

  const [limit, setLimit] = useState(10);

  useEffect(() => {

    const controller = new AbortController();

    async function load() {

      try {

        const response = await fetch(
          "/api/finance/anomalies",
          {
            cache: "no-store",
            signal: controller.signal,
          }
        );

        const result = await response.json();

        if (!response.ok) {
          throw new Error(
            result.error || "Unable to retrieve anomalies."
          );
        }

        if (!controller.signal.aborted) {
          setData(result);
        }

      } catch (err) {

        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Anomaly service unavailable."
          );
        }
      }
    }

    void load();

    return () => controller.abort();

  }, []);

  const items = data?.items ?? [];

  const departments = Array.from(
    new Set(items.map((item) => item.department))
  ).sort();

  const filtered = items.filter((item) => {

    const matchesDepartment =
      department === "all" ||
      item.department === department;

    const matchesPriority =
      priority === "all" ||
      item.priority === priority;

    const matchesSearch =
      `${item.transaction_id} ${item.vendor} ${item.department}`
        .toLowerCase()
        .includes(search.trim().toLowerCase());

    return (
      matchesDepartment &&
      matchesPriority &&
      matchesSearch
    );
  });

  const cards = [
    {
      title: "Unique alerts",
      value: data?.total_alerts ?? "-",
      icon: ShieldAlert,
      color: "text-cyan-400",
    },
    {
      title: "Both models",
      value: data?.both_models ?? "-",
      icon: BrainCircuit,
      color: "text-violet-400",
    },
    {
      title: "High priority",
      value: data?.high_priority ?? "-",
      icon: TriangleAlert,
      color: "text-rose-400",
    },
  ];

  return (

    <section className="space-y-5">

      <div className="border-t border-slate-800 pt-8">

        <h2 className="flex items-center gap-3 text-2xl font-bold">

          <ShieldAlert className="text-cyan-400" />

          Anomaly Investigation Center

        </h2>

        <p className="mt-2 text-sm text-slate-400">
          2026 retrospective benchmark · Isolation Forest
          and statistical anomaly detection
        </p>

        <p className="mt-1 text-xs text-slate-500">
          Independent of the financial period filters above.
          Flagged transactions require human review.
        </p>

      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-rose-400">
          {error}
        </div>
      )}

      {!data && !error && (
        <p className="text-cyan-400">
          Loading anomaly reports...
        </p>
      )}

      {data && (
        <>

          <div className="grid gap-4 md:grid-cols-3">

            {cards.map((card) => (

              <div
                key={card.title}
                className="rounded-2xl border border-slate-800 bg-[#111c2d] p-6"
              >

                <div className="flex justify-between">

                  <span className="text-sm text-slate-400">
                    {card.title}
                  </span>

                  <card.icon
                    size={22}
                    className={card.color}
                  />

                </div>

                <p className="mt-4 text-3xl font-bold">
                  {card.value}
                </p>

              </div>

            ))}

          </div>

          <div className="rounded-2xl border border-slate-800 bg-[#111c2d] p-6">

            <div className="flex flex-wrap items-center justify-between gap-4">

              <h3 className="text-lg font-semibold">
                Transaction Review Queue
              </h3>

              <span className="text-sm text-slate-400">
                {filtered.length} matching alerts
              </span>

            </div>

            <div className="my-5 flex flex-wrap gap-3">

              <div className="flex min-w-56 flex-1 items-center gap-3 rounded-xl border border-slate-700 bg-[#080f1b] px-4">

                <Search
                  size={18}
                  className="text-slate-400"
                />

                <input
                  aria-label="Search transactions"
                  placeholder="Search transaction or vendor..."
                  className="w-full bg-transparent py-3 text-sm outline-none"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setLimit(10);
                  }}
                />

              </div>

              <select
                aria-label="Department filter"
                className="rounded-xl border border-slate-700 bg-[#080f1b] px-4 py-3 text-sm"
                value={department}
                onChange={(e) => {
                  setDepartment(e.target.value);
                  setLimit(10);
                }}
              >

                <option value="all">All departments</option>

                {departments.map((name) => (

                  <option key={name} value={name}>
                    {name}
                  </option>

                ))}

              </select>

              <select
                aria-label="Priority filter"
                className="rounded-xl border border-slate-700 bg-[#080f1b] px-4 py-3 text-sm"
                value={priority}
                onChange={(e) => {
                  setPriority(e.target.value);
                  setLimit(10);
                }}
              >

                <option value="all">All priorities</option>
                <option value="High">High priority</option>
                <option value="Medium">Medium priority</option>
                <option value="Standard">Standard priority</option>

              </select>

            </div>

            <div className="space-y-3">

              {filtered.slice(0, limit).map((item) => (

                <article
                  key={item.transaction_id}
                  className="overflow-hidden rounded-xl border border-slate-700 bg-[#0b1524]"
                >

                  <button
                    type="button"
                    aria-expanded={
                      expanded === item.transaction_id
                    }
                    onClick={() =>
                      setExpanded(
                        expanded === item.transaction_id
                          ? null
                          : item.transaction_id
                      )
                    }
                    className="grid w-full items-center gap-4 p-5 text-left hover:bg-slate-800/40 md:grid-cols-5"
                  >

                    <div>

                      <p className="font-semibold text-cyan-400">
                        {item.transaction_id}
                      </p>

                      <p className="mt-1 text-xs text-slate-400">
                        {item.date}
                      </p>

                    </div>

                    <div>

                      <p className="text-sm font-medium">
                        {item.department}
                      </p>

                      <p className="mt-1 text-xs text-slate-400">
                        Vendor {item.vendor}
                      </p>

                    </div>

                    <div>

                      <p className="font-semibold">
                        {money(item.amount)}
                      </p>

                      <p className="mt-1 text-xs text-rose-400">
                        {item.multiple.toFixed(2)}× median
                      </p>

                    </div>

                    <span className="text-sm text-slate-300">
                      {item.detection}
                    </span>

                    <div className="flex items-center justify-between">

                      <span
                        className={
                          item.priority === "High"
                            ? "rounded-full bg-rose-500/15 px-3 py-1 text-xs text-rose-400"
                            : item.priority === "Medium"
                            ? "rounded-full bg-amber-500/15 px-3 py-1 text-xs text-amber-400"
                            : "rounded-full bg-cyan-500/15 px-3 py-1 text-xs text-cyan-400"
                        }
                      >

                        {item.priority}

                      </span>

                      <ChevronDown size={18} />

                    </div>

                  </button>

                  {expanded === item.transaction_id && (

                    <div className="space-y-5 border-t border-slate-700 p-5">

                      <div className="grid gap-4 md:grid-cols-3">

                        <div>

                          <p className="text-xs text-slate-400">
                            Historical department median
                          </p>

                          <p className="mt-2 font-semibold">
                            {money(item.historical_median)}
                          </p>

                        </div>

                        <div>

                          <p className="text-xs text-slate-400">
                            Statistical MAD score
                          </p>

                          <p className="mt-2 font-semibold">
                            {item.mad_score?.toFixed(3) ??
                              "Outside review queue"}
                          </p>

                        </div>

                        <div>

                          <p className="text-xs text-slate-400">
                            Isolation Forest score
                          </p>

                          <p className="mt-2 font-semibold">
                            {item.forest_score?.toFixed(4) ??
                              "Outside review queue"}
                          </p>

                        </div>

                      </div>

                      <div className="rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-4">

                        <h4 className="font-semibold text-cyan-400">
                          Investigation rationale
                        </h4>

                        <p className="mt-2 text-sm leading-6 text-slate-300">
                          {item.explanation}
                        </p>

                      </div>

                      <Investigation id={item.transaction_id} />

                    </div>

                  )}

                </article>

              ))}

              {!filtered.length && (

                <p className="py-8 text-center text-slate-400">
                  No matching transactions.
                </p>

              )}

            </div>

            {filtered.length > limit && (

              <button
                onClick={() => setLimit(limit + 10)}
                className="mt-5 w-full rounded-xl border border-slate-700 py-3 text-sm text-cyan-400 hover:bg-slate-800"
              >
                Load more transactions
              </button>

            )}

          </div>

        </>
      )}

    </section>
  );
}
