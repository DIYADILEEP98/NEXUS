"use client";

import FinanceCopilot from "./finance-copilot";

import ForecastDashboard from "./forecast-dashboard";

import { useEffect, useState } from "react";

import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";

import {
  TrendingUp,
  TrendingDown,
  Wallet,
  Percent,
  Download,
  RefreshCw,
  TriangleAlert,
  Landmark,
} from "lucide-react";

import NexusShell from "@/components/nexus-shell";
import AnomalyCenter from "@/components/finance/anomaly-center";

type Month = {
  period: string;
  revenue: string;
  expenses: string;
  surplus: string;
};

type Budget = {
  period: string;
  department: string;
  budget: string;
  actual: string;
  variance: string;
  utilization_pct: number;
  status: string;
};

type FinanceData = {
  summary: {
    transactions: number;
    departments: number;
  };
  monthly: Month[];
  budgets: Budget[];
};

const panel =
  "rounded-2xl border border-slate-800 bg-[#111c2d] p-6";

const selectStyle =
  "rounded-xl border border-slate-700 bg-[#111c2d] px-4 py-3 text-sm";

function money(value: number) {
  return new Intl.NumberFormat("en-AE", {
    style: "currency",
    currency: "AED",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

function compact(value: number) {
  return new Intl.NumberFormat("en", {
    notation: "compact",
    maximumFractionDigits: 2,
  }).format(value);
}

function cents(value: string) {
  const amount = Number(value);

  if (!Number.isFinite(amount)) {
    throw new Error("Invalid monetary amount.");
  }

  return Math.round(amount * 100);
}

export default function FinanceDashboard() {

  const [data, setData] = useState<FinanceData | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const [year, setYear] = useState("all");
  const [month, setMonth] = useState("all");
  const [revision, setRevision] = useState(0);

  useEffect(() => {

    const controller = new AbortController();

    async function load() {

      try {

        const response = await fetch("/api/finance", {
          cache: "no-store",
          signal: controller.signal,
        });

        const result = await response.json();

        if (!response.ok) {
          throw new Error(
            result.error || "Unable to load financial data."
          );
        }

        if (!controller.signal.aborted) {
          setData(result);
          setError("");
        }

      } catch (err) {

        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Financial dashboard unavailable."
          );
        }

      } finally {

        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => controller.abort();

  }, [revision]);

  const years = Array.from(
    new Set(
      (data?.monthly ?? []).map(
        (item) => item.period.slice(0, 4)
      )
    )
  ).sort();

  function included(period: string) {

    const yearMatch =
      year === "all" || period.startsWith(year);

    const monthMatch =
      month === "all" || period.slice(5, 7) === month;

    return yearMatch && monthMatch;
  }

  const monthly = (data?.monthly ?? [])
    .filter((item) => included(item.period))
    .map((item) => ({
      period: item.period,
      revenue: cents(item.revenue) / 100,
      expenses: cents(item.expenses) / 100,
      surplus: cents(item.surplus) / 100,
    }));

  const budgets = (data?.budgets ?? [])
    .filter((item) => included(item.period));

  const revenueCents = monthly.reduce(
    (sum, item) => sum + Math.round(item.revenue * 100),
    0
  );

  const expenseCents = monthly.reduce(
    (sum, item) => sum + Math.round(item.expenses * 100),
    0
  );

  const revenue = revenueCents / 100;
  const expenses = expenseCents / 100;

  const surplus = (revenueCents - expenseCents) / 100;

  const margin = revenue
    ? (surplus / revenue) * 100
    : null;

  const departments = Array.from(
    new Set(budgets.map((item) => item.department))
  ).map((department) => {

    const items = budgets.filter(
      (item) => item.department === department
    );

    const budget = items.reduce(
      (sum, item) => sum + cents(item.budget),
      0
    ) / 100;

    const actual = items.reduce(
      (sum, item) => sum + cents(item.actual),
      0
    ) / 100;

    return {
      department,
      budget,
      actual,
      variance: actual - budget,
      utilization: budget ? actual / budget * 100 : 0,
    };

  }).sort((a, b) => b.actual - a.actual);

  const overruns = budgets
    .filter((item) => Number(item.variance) > 0)
    .sort(
      (a, b) =>
        Number(b.variance) - Number(a.variance)
    );

  const cards = [
    {
      title: "Total Revenue",
      value: "AED " + compact(revenue),
      detail: money(revenue),
      icon: TrendingUp,
      color: "text-emerald-400",
    },
    {
      title: "Total Expenses",
      value: "AED " + compact(expenses),
      detail: money(expenses),
      icon: TrendingDown,
      color: "text-rose-400",
    },
    {
      title: "Operating Surplus",
      value: "AED " + compact(surplus),
      detail: money(surplus),
      icon: Wallet,
      color: "text-cyan-400",
    },
    {
      title: "Surplus Margin",
      value: margin === null
        ? "-"
        : margin.toFixed(2) + "%",
      detail: "Surplus relative to revenue",
      icon: Percent,
      color: "text-violet-400",
    },
  ];

  function exportReport() {

    const rows = [
      "Period,Revenue AED,Expenses AED,Surplus AED",
      ...monthly.map((item) =>
        [
          item.period,
          item.revenue.toFixed(2),
          item.expenses.toFixed(2),
          item.surplus.toFixed(2),
        ].join(",")
      ),
    ];

    const blob = new Blob(
      [rows.join("\r\n")],
      { type: "text/csv;charset=utf-8" }
    );

    const url = URL.createObjectURL(blob);

    const anchor = document.createElement("a");

    anchor.href = url;
    anchor.download = `NEXUS_Finance_${year}_${month}.csv`;
    anchor.click();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <NexusShell current="/finance">

      <main className="mx-auto max-w-[1600px] space-y-6 p-5 lg:p-9">

        <div className="flex flex-wrap items-center justify-between gap-4">

          <div>

            <h1 className="flex items-center gap-3 text-3xl font-bold">
              <Landmark className="text-cyan-400" />
              Financial Intelligence
            </h1>

            <p className="mt-2 text-sm text-slate-400">
              Gulf Horizon Manufacturing LLC · Synthetic financial data
            </p>

          </div>

          <div className="flex flex-wrap gap-3">

            <select
              aria-label="Financial year"
              className={selectStyle}
              value={year}
              onChange={(e) => setYear(e.target.value)}
            >

              <option value="all">All years</option>

              {years.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}

            </select>

            <select
              aria-label="Financial month"
              className={selectStyle}
              value={month}
              onChange={(e) => setMonth(e.target.value)}
            >

              <option value="all">All months</option>

              {[
                "January", "February", "March",
                "April", "May", "June",
                "July", "August", "September",
                "October", "November", "December",
              ].map((name, i) => (

                <option
                  key={name}
                  value={String(i + 1).padStart(2, "0")}
                >
                  {name}
                </option>

              ))}

            </select>

            <button
              aria-label="Refresh financial data"
              disabled={loading}
              className={selectStyle}
              onClick={() => {
                setLoading(true);
                setRevision((value) => value + 1);
              }}
            >
              <RefreshCw
                size={18}
                className={loading ? "animate-spin" : ""}
              />
            </button>

            <button
              onClick={exportReport}
              disabled={!monthly.length}
              className="flex items-center gap-2 rounded-xl bg-cyan-400 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-cyan-300 disabled:opacity-50"
            >
              <Download size={18} />
              Export CSV
            </button>

          </div>
        </div>

        {loading && (
          <p className="text-cyan-400">
            Loading financial analytics...
          </p>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-rose-400"
          >
            {error}
          </div>
        )}

        {data && !error && (
          <>

            <p className="text-sm text-slate-400">
              {data.summary.transactions.toLocaleString()}
              {" "}total ledger transactions ·{" "}
              {monthly.length} selected months ·{" "}
              {departments.length} departments
            </p>

            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

              {cards.map((card) => (

                <section className={panel} key={card.title}>

                  <div className="flex items-center justify-between">

                    <span className="text-sm text-slate-400">
                      {card.title}
                    </span>

                    <card.icon
                      size={22}
                      className={card.color}
                    />

                  </div>

                  <p className="mt-5 text-3xl font-bold">
                    {card.value}
                  </p>

                  <p className="mt-2 text-xs text-slate-400">
                    {card.detail}
                  </p>

                </section>

              ))}

            </div>

            <div className="grid gap-5 xl:grid-cols-3">

              <section className={`${panel} xl:col-span-2`}>

                <h2 className="text-lg font-semibold">
                  Revenue vs Expenses
                </h2>

                <p className="mb-6 text-sm text-slate-400">
                  Monthly financial performance in AED
                </p>

                {monthly.length > 0 ? (

                  <ResponsiveContainer width="100%" height={330}>

                    <AreaChart data={monthly}>

                      <defs>

                        <linearGradient
                          id="revenueFill"
                          x1="0" y1="0" x2="0" y2="1"
                        >
                          <stop
                            offset="0%"
                            stopColor="#22d3ee"
                            stopOpacity={0.35}
                          />
                          <stop
                            offset="100%"
                            stopColor="#22d3ee"
                            stopOpacity={0}
                          />
                        </linearGradient>

                        <linearGradient
                          id="expenseFill"
                          x1="0" y1="0" x2="0" y2="1"
                        >
                          <stop
                            offset="0%"
                            stopColor="#fb7185"
                            stopOpacity={0.25}
                          />
                          <stop
                            offset="100%"
                            stopColor="#fb7185"
                            stopOpacity={0}
                          />
                        </linearGradient>

                      </defs>

                      <CartesianGrid
                        stroke="#263449"
                        strokeDasharray="4 4"
                        vertical={false}
                      />

                      <XAxis
                        dataKey="period"
                        stroke="#94a3b8"
                        fontSize={11}
                      />

                      <YAxis
                        stroke="#94a3b8"
                        fontSize={11}
                        tickFormatter={compact}
                      />

                      <Tooltip
                        formatter={(value) => money(Number(value))}
                        contentStyle={{
                          backgroundColor: "#0b1524",
                          borderColor: "#334155",
                          borderRadius: 12,
                        }}
                      />

                      <Legend />

                      <Area
                        type="monotone"
                        dataKey="revenue"
                        name="Revenue"
                        stroke="#22d3ee"
                        strokeWidth={2.5}
                        fill="url(#revenueFill)"
                        dot={monthly.length === 1}
                      />

                      <Area
                        type="monotone"
                        dataKey="expenses"
                        name="Expenses"
                        stroke="#fb7185"
                        strokeWidth={2.5}
                        fill="url(#expenseFill)"
                        dot={monthly.length === 1}
                      />

                    </AreaChart>

                  </ResponsiveContainer>

                ) : (

                  <p>No financial records for this period.</p>

                )}

              </section>

              <section className={panel}>

                <h2 className="flex items-center gap-2 text-lg font-semibold">

                  <TriangleAlert
                    className="text-amber-400"
                    size={20}
                  />

                  Budget Alerts

                </h2>

                <p className="mt-4 text-4xl font-bold text-amber-400">

                  {overruns.length}

                </p>

                <p className="mt-2 text-sm text-slate-400">

                  Department-month overruns

                </p>

                <div className="mt-5 space-y-3">

                  {overruns.slice(0, 5).map((item) => (

                    <div
                      key={item.period + item.department}
                      className="rounded-xl border border-slate-700 bg-[#0b1524] p-3"
                    >

                      <div className="flex items-center justify-between gap-2">

                        <span className="text-sm font-medium">
                          {item.department}
                        </span>

                        <span className="text-xs text-slate-400">
                          {item.period}
                        </span>

                      </div>

                      <p className="mt-2 text-sm font-semibold text-rose-400">

                        +{money(Number(item.variance))}

                      </p>

                    </div>

                  ))}

                  {!overruns.length && (

                    <p className="text-emerald-400">
                      No budget overruns detected.
                    </p>

                  )}

                </div>

              </section>

            </div>

            <section className={panel}>

              <h2 className="text-lg font-semibold">
                Department Spending
              </h2>

              <p className="mb-6 text-sm text-slate-400">
                Approved budget compared with actual expenditure
              </p>

              <ResponsiveContainer width="100%" height={340}>

                <BarChart
                  data={departments}
                  layout="vertical"
                  margin={{ left: 20 }}
                >

                  <CartesianGrid
                    stroke="#263449"
                    horizontal={false}
                    strokeDasharray="4 4"
                  />

                  <XAxis
                    type="number"
                    tickFormatter={compact}
                    stroke="#94a3b8"
                    fontSize={11}
                  />

                  <YAxis
                    type="category"
                    dataKey="department"
                    stroke="#94a3b8"
                    width={145}
                    fontSize={11}
                  />

                  <Tooltip
                    formatter={(value) => money(Number(value))}
                    contentStyle={{
                      backgroundColor: "#0b1524",
                      borderColor: "#334155",
                      borderRadius: 12,
                    }}
                  />

                  <Legend />

                  <Bar
                    dataKey="budget"
                    name="Approved budget"
                    fill="#64748b"
                    radius={[0, 5, 5, 0]}
                  />

                  <Bar
                    dataKey="actual"
                    name="Actual expenditure"
                    fill="#22d3ee"
                    radius={[0, 5, 5, 0]}
                  />

                </BarChart>

              </ResponsiveContainer>

            </section>

            <section className={panel}>

              <h2 className="mb-5 text-lg font-semibold">
                Budget Utilisation
              </h2>

              <div className="overflow-x-auto">

                <table className="w-full text-left text-sm">

                  <thead className="text-slate-400">

                    <tr>
                      <th className="p-3">Department</th>
                      <th className="p-3">Budget</th>
                      <th className="p-3">Actual</th>
                      <th className="p-3">Variance</th>
                      <th className="p-3">Utilisation</th>
                      <th className="p-3">Status</th>
                    </tr>

                  </thead>

                  <tbody>

                    {departments.map((item) => (

                      <tr
                        key={item.department}
                        className="border-t border-slate-800 hover:bg-slate-800/40"
                      >

                        <td className="p-3 font-medium">
                          {item.department}
                        </td>

                        <td className="whitespace-nowrap p-3">
                          {money(item.budget)}
                        </td>

                        <td className="whitespace-nowrap p-3">
                          {money(item.actual)}
                        </td>

                        <td
                          className={
                            item.variance > 0
                              ? "whitespace-nowrap p-3 text-rose-400"
                              : "whitespace-nowrap p-3 text-emerald-400"
                          }
                        >
                          {money(item.variance)}
                        </td>

                        <td className="min-w-36 p-3">

                          <div className="mb-2 text-xs">
                            {item.utilization.toFixed(1)}%
                          </div>

                          <div className="h-2 overflow-hidden rounded-full bg-slate-700">

                            <div
                              className={
                                item.utilization > 100
                                  ? "h-full rounded-full bg-rose-400"
                                  : "h-full rounded-full bg-cyan-400"
                              }
                              style={{
                                width:
                                  Math.min(
                                    100,
                                    item.utilization
                                  ) + "%",
                              }}
                            />

                          </div>

                        </td>

                        <td className="whitespace-nowrap p-3">

                          {item.variance > 0 ? (

                            <span className="rounded-full bg-rose-500/10 px-3 py-1 text-xs text-rose-400">
                              Over budget
                            </span>

                          ) : (

                            <span className="rounded-full bg-emerald-500/10 px-3 py-1 text-xs text-emerald-400">
                              Within budget
                            </span>

                          )}

                        </td>

                      </tr>

                    ))}

                  </tbody>

                </table>

              </div>

            </section>

          </>
        )}

        <>
          <>
          <FinanceCopilot />
          <ForecastDashboard />
        </>
          <AnomalyCenter key={revision} />
        </>

      </main>

    </NexusShell>
  );
}
