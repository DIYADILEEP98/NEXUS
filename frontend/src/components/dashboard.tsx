"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import {
  Bot,
  Activity,
  CheckCircle2,
  ShieldCheck,
  RefreshCw,
  ArrowUpRight,
  Plus,
  TrendingUp,
} from "lucide-react";

import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from "recharts";

import NexusShell from "@/components/nexus-shell";
import SessionMenu from "@/components/session-menu";

import {
  calculateMetrics,
  type Agent,
  type Task,
} from "@/lib/nexus-metrics";

interface DashboardProps {
  user: {
    full_name: string;
    role: string;
  };
}

async function loadRecords<T extends { id: string }>(
  endpoint: string,
  signal: AbortSignal
): Promise<T[]> {
  const records = new Map<string, T>();

  for (let page = 1; page <= 50; page++) {
    const response = await fetch(
      `${endpoint}?page=${page}`,
      {
        cache: "no-store",
        signal,
      }
    );

    if (response.status === 401) {
      window.location.assign("/login");
      throw new Error("Session expired.");
    }

    if (!response.ok) {
      throw new Error(
        `Unable to load ${endpoint}. HTTP ${response.status}`
      );
    }

    const data = await response.json();

    if (
      !Array.isArray(data.items) ||
      !Number.isInteger(data.total_pages)
    ) {
      throw new Error("Unexpected API response.");
    }

    for (const item of data.items as T[]) {
      records.set(item.id, item);
    }

    if (page >= data.total_pages) {
      if (records.size !== data.total) {
        throw new Error(
          "Records changed during loading. Please refresh."
        );
      }

      return Array.from(records.values());
    }
  }

  throw new Error("Dashboard pagination limit reached.");
}

export default function Dashboard({ user }: DashboardProps) {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [days, setDays] = useState(7);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [updated, setUpdated] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function loadDashboard() {
      try {
        const [agentData, taskData] = await Promise.all([
          loadRecords<Agent>("/api/agents", controller.signal),
          loadRecords<Task>("/api/tasks", controller.signal),
        ]);

        if (!controller.signal.aborted) {
          setAgents(agentData);
          setTasks(taskData);
          setUpdated(Date.now());
          setError("");
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load dashboard"
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadDashboard();

    return () => controller.abort();
  }, [revision]);

  const metrics = calculateMetrics(
    agents,
    tasks,
    days,
    updated ?? 0
  );

  const cards = [
    {
      title: "Active Agents",
      value: metrics.activeAgents,
      description: `${metrics.totalAgents} accessible agents`,
      icon: Bot,
      color: "text-cyan-400",
      href: "/agents",
    },
    {
      title: "Tasks Created",
      value: metrics.totalTasks,
      description: `Last ${days} days`,
      icon: Activity,
      color: "text-blue-400",
      href: "/tasks",
    },
    {
      title: "Success Rate",
      value: metrics.successRate,
      description: `${metrics.completed} completed · ${metrics.failed} failed`,
      icon: CheckCircle2,
      color: "text-emerald-400",
      href: "/tasks",
    },
    {
      title: "Pending Approvals",
      value: metrics.pendingApprovals,
      description: "All outstanding reviews",
      icon: ShieldCheck,
      color: "text-amber-400",
      href: "/tasks?status=awaiting_approval",
    },
  ];

  return (
    <NexusShell current="/">

      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 px-6 py-4">

        <div>
          <h2 className="font-semibold text-white">
            Command Center
          </h2>

          <div className="mt-1 flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                loading
                  ? "bg-amber-400"
                  : error
                  ? "bg-red-400"
                  : "bg-emerald-400"
              }`}
            />

            <span className="text-xs text-slate-400">
              {loading
                ? "Loading workspace"
                : error
                ? "Data unavailable"
                : "Workspace connected"}
            </span>
          </div>
        </div>

        <SessionMenu
          fullName={user.full_name}
          role={user.role}
        />
      </header>

      <main className="mx-auto max-w-[1600px] space-y-6 p-5 lg:p-8">

        <div className="flex flex-wrap items-center justify-between gap-4">

          <div>
            <h1 className="text-3xl font-bold tracking-tight">
              Executive Overview
            </h1>

            <p className="mt-2 text-sm text-slate-400">
              AI operations and automation performance
            </p>
          </div>

          <div className="flex flex-wrap gap-3">

            <select
              aria-label="Date range"
              value={days}
              onChange={(event) =>
                setDays(Number(event.target.value))
              }
              className="rounded-lg border border-slate-700 bg-[#111c2e] px-4 py-2 text-sm"
            >
              <option value={7}>Last 7 days</option>
              <option value={14}>Last 14 days</option>
              <option value={30}>Last 30 days</option>
            </select>

            <button
              aria-label="Refresh dashboard"
              disabled={loading}
              onClick={() => {
                setLoading(true);
                setRevision((value) => value + 1);
              }}
              className="rounded-lg border border-slate-700 p-3 hover:bg-slate-800"
            >
              <RefreshCw
                className={`h-4 w-4 ${
                  loading ? "animate-spin" : ""
                }`}
              />
            </button>

            <Link
              href="/tasks"
              className="flex items-center gap-2 rounded-lg bg-cyan-400 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-300"
            >
              <Plus className="h-4 w-4" />
              Manage Tasks
            </Link>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-red-400"
          >
            {error}
          </div>
        )}

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[1, 2, 3, 4].map((value) => (
              <div
                key={value}
                className="h-36 animate-pulse rounded-2xl bg-slate-800"
              />
            ))}
          </div>
        ) : !error && (
          <>
            <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

              {cards.map((card) => {
                const Icon = card.icon;

                return (
                  <Link
                    key={card.title}
                    href={card.href}
                    className="rounded-2xl border border-slate-800 bg-[#111c2e] p-5 transition hover:border-cyan-700"
                  >
                    <div className="flex items-center justify-between">

                      <p className="text-sm text-slate-400">
                        {card.title}
                      </p>

                      <Icon className={`h-5 w-5 ${card.color}`} />
                    </div>

                    <h2 className="mt-4 text-3xl font-bold">
                      {card.value}
                    </h2>

                    <p className="mt-2 text-xs text-slate-400">
                      {card.description}
                    </p>
                  </Link>
                );
              })}
            </section>

            <section className="grid gap-5 xl:grid-cols-3">

              <div className="min-w-0 rounded-2xl border border-slate-800 bg-[#111c2e] p-5 xl:col-span-2">

                <h2 className="flex items-center gap-2 text-lg font-semibold">
                  <TrendingUp className="h-5 w-5 text-cyan-400" />
                  Task Activity
                </h2>

                <p className="mb-5 mt-1 text-xs text-slate-400">
                  Daily task creation and outcomes by creation date
                </p>

                {metrics.totalTasks > 0 ? (
                  <ResponsiveContainer width="100%" height={285}>
                    <AreaChart data={metrics.activity}>

                      <defs>
                        <linearGradient
                          id="activityFill"
                          x1="0"
                          y1="0"
                          x2="0"
                          y2="1"
                        >
                          <stop
                            offset="5%"
                            stopColor="#22d3ee"
                            stopOpacity={0.35}
                          />
                          <stop
                            offset="95%"
                            stopColor="#22d3ee"
                            stopOpacity={0}
                          />
                        </linearGradient>
                      </defs>

                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="#243247"
                      />

                      <XAxis
                        dataKey="date"
                        stroke="#94a3b8"
                        fontSize={11}
                      />

                      <YAxis
                        stroke="#94a3b8"
                        fontSize={11}
                        allowDecimals={false}
                      />

                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0f172a",
                          border: "1px solid #334155",
                          borderRadius: "10px",
                        }}
                      />

                      <Area
                        type="monotone"
                        dataKey="created"
                        name="Created"
                        stroke="#22d3ee"
                        strokeWidth={2}
                        fill="url(#activityFill)"
                      />

                      <Area
                        type="monotone"
                        dataKey="completed"
                        name="Completed"
                        stroke="#10b981"
                        strokeWidth={2}
                        fill="none"
                      />

                      <Area
                        type="monotone"
                        dataKey="failed"
                        name="Failed"
                        stroke="#f43f5e"
                        strokeWidth={2}
                        fill="none"
                      />

                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <p className="py-20 text-center text-slate-400">
                    No tasks recorded in this period.
                  </p>
                )}

                <div className="mt-3 flex flex-wrap gap-5 text-xs">
                  <span className="text-cyan-400">● Created</span>
                  <span className="text-emerald-400">● Completed</span>
                  <span className="text-rose-400">● Failed</span>
                </div>
              </div>

              <div className="min-w-0 rounded-2xl border border-slate-800 bg-[#111c2e] p-5">

                <h2 className="text-lg font-semibold">
                  Task Distribution
                </h2>

                {metrics.totalTasks > 0 && (
                  <ResponsiveContainer width="100%" height={200}>
                    <PieChart>
                      <Pie
                        data={metrics.statusDistribution.filter(
                          (item) => item.value > 0
                        )}
                        dataKey="value"
                        innerRadius={58}
                        outerRadius={82}
                        paddingAngle={3}
                        stroke="none"
                      >
                        {metrics.statusDistribution
                          .filter((item) => item.value > 0)
                          .map((entry) => (
                            <Cell
                              key={entry.name}
                              fill={entry.color}
                            />
                          ))}
                      </Pie>

                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                )}

                <div className="mt-3 space-y-2">
                  {metrics.statusDistribution.map((item) => (
                    <div
                      key={item.name}
                      className="flex items-center justify-between text-sm"
                    >
                      <div className="flex items-center gap-2">

                        <span
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: item.color }}
                        />

                        <span className="text-slate-400">
                          {item.name}
                        </span>
                      </div>

                      <span>{item.value}</span>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            <section className="rounded-2xl border border-slate-800 bg-[#111c2e] p-5">

              <div className="mb-5 flex items-center justify-between">

                <h2 className="text-lg font-semibold">
                  Recent Task Executions
                </h2>

                <Link
                  href="/tasks"
                  className="flex items-center gap-1 text-sm text-cyan-400"
                >
                  View all
                  <ArrowUpRight className="h-4 w-4" />
                </Link>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">

                  <thead className="text-slate-400">
                    <tr>
                      <th className="pb-4">Task</th>
                      <th className="pb-4">Agent</th>
                      <th className="pb-4">Priority</th>
                      <th className="pb-4">Status</th>
                      <th className="pb-4">Created</th>
                    </tr>
                  </thead>

                  <tbody>
                    {metrics.recentTasks.map((task) => (
                      <tr
                        key={task.id}
                        className="border-t border-slate-800"
                      >
                        <td className="py-4 pr-4">
                          {task.title}
                        </td>

                        <td className="pr-4 text-slate-400">
                          {agents.find(
                            (agent) => agent.id === task.agent_id
                          )?.name ||
                            (task.agent_id
                              ? "Agent unavailable"
                              : "Unassigned")}
                        </td>

                        <td className="pr-4 capitalize">
                          {task.priority}
                        </td>

                        <td className="pr-4">
                          <span
                            className={`rounded-full px-3 py-1 text-xs capitalize ${
                              task.status === "completed"
                                ? "bg-emerald-500/10 text-emerald-400"
                                : task.status === "failed"
                                ? "bg-red-500/10 text-red-400"
                                : "bg-amber-500/10 text-amber-400"
                            }`}
                          >
                            {task.status.replaceAll("_", " ")}
                          </span>
                        </td>

                        <td className="whitespace-nowrap text-slate-400">
                          {new Date(
                            task.created_at
                          ).toLocaleDateString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>

                </table>

                {metrics.recentTasks.length === 0 && (
                  <p className="py-8 text-center text-slate-400">
                    No recent tasks.
                  </p>
                )}
              </div>
            </section>

            <p className="text-xs text-slate-500">
              Success rate uses completed and failed tasks.
              Activity dates use UTC. Pending approvals include
              all outstanding requests.
            </p>
          </>
        )}

      </main>
    </NexusShell>
  );
}
