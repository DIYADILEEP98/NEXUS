"use client";

import { useState } from "react";
import {
  Calculator,
  TrendingUp,
  Wallet,
  CalendarDays,
  CircleDollarSign,
} from "lucide-react";

export default function FinanceTaskForm() {
  const [revenue, setRevenue] = useState("");
  const [expenses, setExpenses] = useState("");
  const [currency, setCurrency] = useState("AED");
  const [period, setPeriod] = useState("");

  const amountPattern = /^\d{1,12}(\.\d{1,2})?$/;

  const validAmounts =
    amountPattern.test(revenue) &&
    amountPattern.test(expenses);

  const revenueValue = Number(revenue);
  const expenseValue = Number(expenses);

  const profit = revenueValue - expenseValue;

  const margin =
    revenueValue > 0
      ? ((profit / revenueValue) * 100).toFixed(2)
      : null;

  const formatMoney = (value: number) =>
    new Intl.NumberFormat("en-AE", {
      style: "currency",
      currency,
      minimumFractionDigits: 2,
    }).format(value);

  const payload = {
    prompt_name: "financial_analysis",
    prompt_version: 1,
    variables: {
      revenue,
      expenses,
      currency,
      period: period.trim(),
    },
  };

  const inputStyle =
    "w-full rounded-lg border border-slate-700 bg-[#0a101c] px-4 py-3 text-white outline-none focus:border-cyan-400";

  return (
    <section className="space-y-5 rounded-xl border border-cyan-500/20 bg-[#0c1727] p-5">

      <div className="flex items-center gap-3">

        <div className="rounded-lg bg-cyan-400/10 p-3">
          <Calculator className="h-6 w-6 text-cyan-400" />
        </div>

        <div>
          <h3 className="text-lg font-semibold text-white">
            Financial Analysis
          </h3>

          <p className="text-sm text-slate-400">
            Enter the financial figures for your reporting period.
          </p>
        </div>

      </div>

      <div className="grid gap-5 md:grid-cols-2">

        <label className="space-y-2">

          <span className="flex items-center gap-2 text-sm text-slate-300">
            <CalendarDays className="h-4 w-4 text-cyan-400" />
            Reporting Period
          </span>

          <input
            type="text"
            required
            maxLength={80}
            pattern=".*\S.*"
            placeholder="December 2026"
            value={period}
            onChange={(event) => setPeriod(event.target.value)}
            className={inputStyle}
          />
        </label>

        <label className="space-y-2">

          <span className="flex items-center gap-2 text-sm text-slate-300">
            <CircleDollarSign className="h-4 w-4 text-cyan-400" />
            Currency
          </span>

          <select
            value={currency}
            onChange={(event) => setCurrency(event.target.value)}
            className={inputStyle}
          >
            <option value="AED">AED - UAE Dirham</option>
            <option value="USD">USD - US Dollar</option>
            <option value="EUR">EUR - Euro</option>
            <option value="GBP">GBP - British Pound</option>
            <option value="INR">INR - Indian Rupee</option>
          </select>

        </label>

        <label className="space-y-2">

          <span className="flex items-center gap-2 text-sm text-slate-300">
            <TrendingUp className="h-4 w-4 text-emerald-400" />
            Total Revenue
          </span>

          <input
            type="text"
            inputMode="decimal"
            required
            pattern="[0-9]{1,12}([.][0-9]{1,2})?"
            title="Enter a non-negative amount without commas."
            placeholder="150000"
            value={revenue}
            onChange={(event) => setRevenue(event.target.value)}
            className={inputStyle}
          />
        </label>

        <label className="space-y-2">

          <span className="flex items-center gap-2 text-sm text-slate-300">
            <Wallet className="h-4 w-4 text-amber-400" />
            Total Expenses
          </span>

          <input
            type="text"
            inputMode="decimal"
            required
            pattern="[0-9]{1,12}([.][0-9]{1,2})?"
            title="Enter a non-negative amount without commas."
            placeholder="112000"
            value={expenses}
            onChange={(event) => setExpenses(event.target.value)}
            className={inputStyle}
          />
        </label>

      </div>

      {validAmounts && (
        <div className="grid gap-4 md:grid-cols-2">

          <div className="rounded-xl border border-slate-700 bg-[#111c2e] p-5">

            <p className="text-sm text-slate-400">
              Estimated Profit
            </p>

            <h3
              className={`mt-2 text-2xl font-bold ${
                profit >= 0
                  ? "text-emerald-400"
                  : "text-red-400"
              }`}
            >
              {formatMoney(profit)}
            </h3>
          </div>

          <div className="rounded-xl border border-slate-700 bg-[#111c2e] p-5">

            <p className="text-sm text-slate-400">
              Estimated Profit Margin
            </p>

            <h3 className="mt-2 text-2xl font-bold text-cyan-400">
              {margin === null ? "Undefined" : `${margin}%`}
            </h3>
          </div>

        </div>
      )}

      <p className="text-xs text-slate-400">
        Preview calculated locally. Final financial metrics are
        validated by the backend calculation engine.
      </p>

      <input
        type="hidden"
        name="input_data"
        value={JSON.stringify(payload)}
      />

    </section>
  );
}
