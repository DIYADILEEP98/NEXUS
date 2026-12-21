"use client";

import { useEffect, useState } from "react";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";

import {
  TrendingUp,
  Download,
  RefreshCw,
} from "lucide-react";

import { fetchForecast } from "./forecast-action";

type Metric = {
  mae_aed: number;
  wape_pct: number | null;
};

type Model = {
  model: string;
  test: Metric;
  seasonal_test: Metric;
  validation: Record<string, Metric>;
};

type Monthly = {
  month: string;
  revenue: number;
  expenses: number;
};

type Prediction = Monthly & {
  surplus: number;
};

type Forecast = {
  period: string;
  history: Monthly[];
  forecast: Prediction[];
  quarter: {
    revenue: number;
    expenses: number;
    surplus: number;
    margin: number | null;
  };
  series: {
    revenue: Model;
    expense: Model;
  };
};

const modelNames: Record<string, string> = {
  last: "Last observed value",
  mean3: "3-month moving average",
  seasonal: "Seasonal baseline",
  seasonal_shift: "Seasonal trend adjustment",
};

function currency(value: number) {
  return "AED " + Number(value).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function percentage(value: number | null) {
  return value === null
    ? "Unavailable"
    : Number(value).toFixed(2) + "%";
}

export default function ForecastDashboard() {
  const [data, setData] = useState<Forecast | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [period, setPeriod] = useState(12);

  useEffect(() => {
    let active = true;

    fetchForecast()
      .then(result => {
        if (!active) return;

        if (result.error) {
          setError(result.error);
        } else {
          setData(result.data);
        }
      })
      .catch(() => {
        if (active) {
          setError("Forecast request failed.");
        }
      });

    return () => {
      active = false;
    };
  }, [revision]);

  function refresh() {
    setError("");
    setData(null);
    setRevision(value => value + 1);
  }

  function exportCSV() {
    if (!data) return;

    const rows = [
      "Month,Revenue_AED,Expenses_AED,Surplus_AED",
      ...data.forecast.map(row =>
        [
          row.month,
          Number(row.revenue).toFixed(2),
          Number(row.expenses).toFixed(2),
          Number(row.surplus).toFixed(2),
        ].join(",")
      ),
    ];

    const blob = new Blob(
      [rows.join("\r\n")],
      { type: "text/csv;charset=utf-8" }
    );

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = "NEXUS_Q1_2027_Forecast.csv";
    link.click();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  if (error) {
    return (
      <section className="mt-8 rounded-xl border border-rose-800 bg-rose-950/20 p-6">
        <p role="alert" className="text-rose-300">
          {error}
        </p>

        <button
          type="button"
          onClick={refresh}
          className="mt-4 text-cyan-400"
        >
          Retry forecast
        </button>
      </section>
    );
  }

  if (!data) {
    return (
      <section className="mt-8 animate-pulse rounded-xl bg-[#121d2e] p-8 text-slate-400">
        Calculating financial forecasts...
      </section>
    );
  }

  const historical = data.history.slice(-period);

  const chartData = [
    ...historical.map((row, index) => ({
      month: row.month,
      Revenue: Number(row.revenue),
      Expenses: Number(row.expenses),
      ForecastRevenue:
        index === historical.length - 1
          ? Number(row.revenue)
          : null,
      ForecastExpenses:
        index === historical.length - 1
          ? Number(row.expenses)
          : null,
    })),

    ...data.forecast.map(row => ({
      month: row.month,
      Revenue: null,
      Expenses: null,
      ForecastRevenue: Number(row.revenue),
      ForecastExpenses: Number(row.expenses),
    })),
  ];

  const cards = [
    {
      label: "Forecast Revenue",
      value: currency(data.quarter.revenue),
      color: "text-cyan-400",
    },
    {
      label: "Forecast Expenses",
      value: currency(data.quarter.expenses),
      color: "text-rose-400",
    },
    {
      label: "Projected Surplus",
      value: currency(data.quarter.surplus),
      color: "text-emerald-400",
    },
    {
      label: "Projected Margin",
      value: percentage(data.quarter.margin),
      color: "text-violet-400",
    },
  ];

  return (
    <section className="mt-10 space-y-6 text-white">

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <TrendingUp className="text-cyan-400" size={28} />

            <h2 className="text-2xl font-bold">
              Predictive Financial Intelligence
            </h2>
          </div>

          <p className="mt-2 text-sm text-slate-400">
            {data.period} · Three-month forecast · Synthetic financial data
          </p>
        </div>

        <div className="flex flex-wrap gap-3">
          <select
            aria-label="Historical chart period"
            value={period}
            onChange={event =>
              setPeriod(Number(event.target.value))
            }
            className="rounded-lg border border-slate-700 bg-[#121d2e] px-4 py-3 text-sm"
          >
            <option value={6}>6 months history</option>
            <option value={12}>12 months history</option>
            <option value={24}>24 months history</option>
            <option value={36}>36 months history</option>
          </select>

          <button
            type="button"
            aria-label="Refresh forecast"
            onClick={refresh}
            className="rounded-lg border border-slate-700 p-3 hover:bg-slate-800"
          >
            <RefreshCw size={18} />
          </button>

          <button
            type="button"
            onClick={exportCSV}
            className="flex items-center gap-2 rounded-lg bg-cyan-400 px-5 py-3 font-semibold text-slate-950 hover:bg-cyan-300"
          >
            <Download size={18} />
            Export Forecast
          </button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(card => (
          <div
            key={card.label}
            className="rounded-2xl border border-slate-800 bg-[#121d2e] p-6"
          >
            <p className="text-sm text-slate-400">
              {card.label}
            </p>

            <p className={
              "mt-4 text-2xl font-bold " + card.color
            }>
              {card.value}
            </p>

            <p className="mt-3 text-xs text-slate-500">
              January – March 2027
            </p>
          </div>
        ))}
      </div>

      <div className="rounded-2xl border border-slate-800 bg-[#121d2e] p-6">
        <h3 className="text-lg font-semibold">
          Historical vs Forecast Performance
        </h3>

        <p className="mt-2 text-sm text-slate-400">
          Solid lines show historical values. Dashed lines show predictions.
        </p>

        <div className="mt-6 h-[380px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData}>
              <CartesianGrid
                stroke="#273449"
                strokeDasharray="4 4"
              />

              <XAxis
                dataKey="month"
                stroke="#94a3b8"
                tick={{ fontSize: 11 }}
                minTickGap={25}
              />

              <YAxis
                stroke="#94a3b8"
                tickFormatter={value =>
                  `${(Number(value) / 1000).toFixed(0)}K`
                }
              />

              <Tooltip
                contentStyle={{
                  backgroundColor: "#0b1220",
                  border: "1px solid #334155",
                  borderRadius: 12,
                }}
                formatter={value =>
                  currency(Number(value))
                }
              />

              <Legend />

              <Line
                dataKey="Revenue"
                stroke="#22d3ee"
                strokeWidth={3}
                dot={false}
                type="linear"
              />

              <Line
                dataKey="Expenses"
                stroke="#fb7185"
                strokeWidth={3}
                dot={false}
                type="linear"
              />

              <Line
                dataKey="ForecastRevenue"
                name="Predicted revenue"
                stroke="#34d399"
                strokeDasharray="7 5"
                strokeWidth={3}
                type="linear"
              />

              <Line
                dataKey="ForecastExpenses"
                name="Predicted expenses"
                stroke="#fbbf24"
                strokeDasharray="7 5"
                strokeWidth={3}
                type="linear"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-[#121d2e] p-6">
        <h3 className="text-lg font-semibold">
          Monthly Financial Projections
        </h3>

        <div className="mt-5 overflow-x-auto">
          <table className="w-full min-w-[650px] text-left text-sm">
            <thead className="text-slate-400">
              <tr>
                <th className="py-4">Month</th>
                <th>Revenue</th>
                <th>Expenses</th>
                <th>Operating surplus</th>
              </tr>
            </thead>

            <tbody>
              {data.forecast.map(row => (
                <tr
                  key={row.month}
                  className="border-t border-slate-700"
                >
                  <td className="py-5 font-medium">
                    {row.month}
                  </td>

                  <td className="text-cyan-400">
                    {currency(row.revenue)}
                  </td>

                  <td className="text-rose-400">
                    {currency(row.expenses)}
                  </td>

                  <td className={
                    Number(row.surplus) >= 0
                      ? "text-emerald-400"
                      : "text-rose-400"
                  }>
                    {currency(row.surplus)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {(["revenue", "expense"] as const).map(kind => {
          const model = data.series[kind];

          return (
            <div
              key={kind}
              className="rounded-2xl border border-slate-800 bg-[#121d2e] p-6"
            >
              <h3 className="text-lg font-semibold capitalize">
                {kind} Forecast Evaluation
              </h3>

              <p className="mt-3 text-cyan-400">
                {modelNames[model.model] ?? model.model}
              </p>

              <div className="mt-5 grid grid-cols-2 gap-4">
                <div className="rounded-xl bg-[#0b1220] p-4">
                  <p className="text-xs text-slate-400">
                    Test WAPE
                  </p>

                  <p className="mt-2 text-2xl font-bold text-emerald-400">
                    {percentage(model.test.wape_pct)}
                  </p>
                </div>

                <div className="rounded-xl bg-[#0b1220] p-4">
                  <p className="text-xs text-slate-400">
                    Seasonal baseline WAPE
                  </p>

                  <p className="mt-2 text-2xl font-bold text-amber-400">
                    {percentage(model.seasonal_test.wape_pct)}
                  </p>
                </div>
              </div>

              <p className="mt-4 text-sm text-slate-300">
                Test MAE: {currency(model.test.mae_aed)}
              </p>

              <h4 className="mt-6 font-medium">
                Validation model comparison
              </h4>

              <div className="mt-3 space-y-3">
                {Object.entries(model.validation).map(
                  ([name, metrics]) => (
                    <div
                      key={name}
                      className="flex flex-wrap justify-between gap-2 border-b border-slate-700 py-3 text-sm"
                    >
                      <span className={
                        name === model.model
                          ? "font-semibold text-cyan-400"
                          : "text-slate-400"
                      }>
                        {modelNames[name] ?? name}
                        {name === model.model ? " · Selected" : ""}
                      </span>

                      <span>
                        {currency(metrics.mae_aed)}
                      </span>
                    </div>
                  )
                )}
              </div>

              <p className="mt-4 text-xs text-slate-500">
                Selection by validation MAE. Test period July–December 2026.
                Lower error is better.
              </p>
            </div>
          );
        })}
      </div>

      <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-5 text-sm text-amber-200">
        <strong>Forecast limitations</strong>

        <p className="mt-2 leading-6 text-slate-300">
          Projections use 36 months of synthetic financial history.
          Performance was evaluated over six held-out months.
          Future results may differ from these estimates.
          Management review is required before financial decisions.
        </p>
      </div>

    </section>
  );
}
