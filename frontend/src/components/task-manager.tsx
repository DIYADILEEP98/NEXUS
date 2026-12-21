"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import {
  ArrowLeft, Bot, ChevronLeft, ChevronRight, Clock, FileJson,
  ListChecks, Play, Plus, RefreshCw, Search, ShieldCheck,
} from "lucide-react";

type TaskStatus =
  "pending" | "queued" | "running" | "awaiting_approval" | "completed" | "failed" | "cancelled";
type Priority = "low" | "medium" | "high" | "critical";

type AgentOption = {
  id: string;
  name: string;
  status: string;
  model_name: string | null;
  requires_approval: boolean;
};
type AgentOptions = { items: AgentOption[]; total: number };

type TaskSummary = {
  id: string;
  title: string;
  status: TaskStatus;
  priority: Priority;
  agent_id: string | null;
  retry_count: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
};
type TaskDetail = TaskSummary & {
  description: string | null;
  input_data: Record<string, unknown> | null;
  output_data: Record<string, unknown> | null;
  error_message: string | null;
};
type TaskList = { items: TaskSummary[]; total: number; page: number; total_pages: number };

const statuses: TaskStatus[] = [
  "pending", "queued", "running", "awaiting_approval", "completed", "failed", "cancelled",
];

const priorities: Priority[] = ["low", "medium", "high", "critical"];
const inputStyle = "w-full rounded-lg border border-slate-700 bg-[#0a101c] p-3 text-sm text-slate-200 outline-none focus:border-cyan-400";
const controlStyle = "rounded-lg border border-slate-700 px-3 py-2 text-sm hover:border-cyan-400 disabled:opacity-40";
const stateColors: Record<TaskStatus, string> = {
  pending: "bg-slate-800 text-slate-300",
  queued: "bg-blue-500/15 text-blue-300",
  running: "bg-cyan-500/15 text-cyan-300",
  awaiting_approval: "bg-amber-500/15 text-amber-300",
  completed: "bg-emerald-500/15 text-emerald-300",
  failed: "bg-red-500/15 text-red-300",
  cancelled: "bg-slate-800 text-slate-400",
};
const label = (value: string) => value.replaceAll("_", " ");

async function taskApi<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, { ...options, cache: "no-store" });
  if (response.status === 401) {
    window.location.assign("/login");
    throw new Error("Your session has expired.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || "Task request failed.");
  return data as T;
}

function statusBadge(status: TaskStatus) {
  return <span className={`inline-flex rounded-full px-3 py-1 text-xs capitalize ${stateColors[status] || "bg-slate-800 text-slate-300"}`}>{label(status)}</span>;
}

export default function TaskManager() {
  const [tasks, setTasks] = useState<TaskList | null>(null);
  const [agents, setAgents] = useState<AgentOptions>({ items: [], total: 0 });
  const [agentError, setAgentError] = useState("");
  const [page, setPage] = useState(1);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("");
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<TaskDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [assignedAgent, setAssignedAgent] = useState("");
  const [comments, setComments] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const params = new URLSearchParams({ page: String(page), search, status: filter });
        const data = await taskApi<TaskList>(`/api/tasks?${params}`, { signal: controller.signal });
        if (!controller.signal.aborted) setTasks(data);
      } catch (error) {
        if (!controller.signal.aborted) {
          setTasks(null);
          setError(error instanceof Error ? error.message : "Unable to retrieve tasks.");
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    load();
    return () => controller.abort();
  }, [page, search, filter, revision]);

  useEffect(() => {
    const controller = new AbortController();
    async function loadAgents() {
      try {
        const data = await taskApi<AgentOptions>("/api/tasks?view=agents", { signal: controller.signal });
        if (!controller.signal.aborted) {
          setAgents(data);
          setAgentError("");
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setAgents({ items: [], total: 0 });
          setAgentError(error instanceof Error ? error.message : "Unable to retrieve active agents.");
        }
      }
    }
    loadAgents();
    return () => controller.abort();
  }, [revision]);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    async function loadDetail() {
      try {
        const data = await taskApi<TaskDetail>(
          `/api/tasks?id=${encodeURIComponent(selectedId!)}`,
          { signal: controller.signal }
        );
        if (!controller.signal.aborted) {
          setDetail(data);
          setAssignedAgent(data.agent_id || "");
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setDetail(null);
          setError(error instanceof Error ? error.message : "Unable to load task details.");
        }
      } finally {
        if (!controller.signal.aborted) setDetailLoading(false);
      }
    }
    loadDetail();
    return () => controller.abort();
  }, [selectedId, revision]);

  function refresh() {
    setLoading(true);
    if (selectedId) setDetailLoading(true);
    setRevision((value) => value + 1);
  }

  function selectTask(id: string) {
    setDetail(null);
    setDetailLoading(true);
    setComments("");
    setReason("");
    setSelectedId(id);
    setRevision((value) => value + 1);
  }

  async function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setError("");
    setMessage("");
    let inputData: Record<string, unknown> | null = null;
    try {
      const raw = String(values.get("input_data") || "").trim();
      if (raw) {
        const parsed: unknown = JSON.parse(raw);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          throw new Error("Input data must be a JSON object.");
        }
        inputData = parsed as Record<string, unknown>;
      }
    } catch {
      setError("Input data must be a valid JSON object, or leave it empty.");
      return;
    }

    setBusy(true);
    try {
      const created = await taskApi<{ id: string; status: TaskStatus }>("/api/tasks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: String(values.get("title") || ""),
          description: String(values.get("description") || "") || null,
          priority: String(values.get("priority") || "medium"),
          agent_id: String(values.get("agent_id") || "") || null,
          input_data: inputData,
        }),
      });
      form.reset();
      setShowCreate(false);
      setPage(1);
      setSearchDraft("");
      setSearch("");
      setFilter("");
      setMessage(`Task created. Current state: ${label(created.status)}.`);
      selectTask(created.id);
      setLoading(true);
    } catch (error) {
      setError(error instanceof Error ? error.message : "Task creation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function changeTask(
    action: "assign" | "unassign" | "queue" | "execute" | "retry" | "cancel" | "approve" | "reject"
  ) {
    if (!detail || busy || detailLoading) return;
    if (action === "assign" && !assignedAgent) { setError("Choose an active agent."); return; }
    if (action === "reject" && !comments.trim()) { setError("Enter a rejection explanation."); return; }
    if (action === "cancel" && !reason.trim()) { setError("Enter a cancellation reason."); return; }
    if (action === "execute" && !window.confirm(
      "Execute this queued task using the configured model and permitted tools? Verify the input, registered prompt and provider configuration first. A timeout does not necessarily mean execution stopped."
    )) return;

    setBusy(true);
    setError("");
    setMessage("");
    const payload = {
      id: detail.id, action,
      ...(action === "assign" ? { agent_id: assignedAgent } : {}),
      ...(action === "cancel" ? { reason } : {}),
      ...(["approve", "reject"].includes(action) ? { comments: comments || null } : {}),
    };

    try {
      const result = await taskApi<{ status: TaskStatus }>("/api/tasks", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setMessage(`Task updated. Current state: ${label(result.status)}.`);
      setComments("");
      setReason("");
      refresh();
    } catch (error) {
      setError(error instanceof Error ? error.message : "Task operation failed.");
      refresh();
    } finally {
      setBusy(false);
    }
  }

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPage(1);
    setSearch(searchDraft.trim());
    refresh();
  }

  function agentName(id: string | null) {
    if (!id) return "Unassigned";
    return agents.items.find((agent) => agent.id === id)?.name || id;
  }

  return (
    <main className="min-h-screen bg-[#0a101c] p-6 text-slate-200 lg:p-10">
      <div className="mx-auto max-w-[1500px]">
        <div className="mb-7 flex flex-wrap gap-5">
          <Link href="/" className="flex items-center gap-2 text-sm text-slate-400 hover:text-cyan-400"><ArrowLeft className="h-4 w-4" />Command Center</Link>
          <Link href="/agents" className="flex items-center gap-2 text-sm text-slate-400 hover:text-cyan-400"><Bot className="h-4 w-4" />AI Agents</Link>
        </div>

        <div className="mb-7 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="flex items-center gap-3 text-3xl font-bold text-white"><ListChecks className="h-8 w-8 text-cyan-400" />Task Execution Center</h1>
            <p className="mt-2 text-sm text-slate-400">Create business objectives, assign active agents, and monitor execution.</p>
          </div>
          <button onClick={() => setShowCreate(!showCreate)} disabled={busy}
            className="flex items-center gap-2 rounded-lg bg-cyan-400 px-4 py-3 text-sm font-semibold text-slate-950 disabled:opacity-40">
            <Plus className="h-4 w-4" />{showCreate ? "Close form" : "Create task"}
          </button>
        </div>

        {error && <div role="alert" className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">{error}</div>}
        {message && <div role="status" className="mb-5 rounded-lg bg-emerald-500/10 p-4 text-sm text-emerald-400">{message}</div>}
        {agentError && <p role="alert" className="mb-5 text-sm text-amber-400">Agent list: {agentError}</p>}

        {showCreate && (
          <form onSubmit={createTask} className="mb-7 space-y-5 rounded-xl border border-slate-800 bg-[#111c2e] p-6">
            <h2 className="text-xl font-semibold text-white">New business objective</h2>
            <label className="block space-y-2 text-sm"><span>Task title</span>
              <input name="title" maxLength={250} required className={inputStyle} placeholder="Research UAE manufacturing companies" />
            </label>
            <label className="block space-y-2 text-sm"><span>Description</span>
              <textarea name="description" maxLength={10000} rows={3} className={inputStyle} placeholder="Describe the objective and expected deliverable" />
            </label>
            <div className="grid gap-4 md:grid-cols-2">
              <label className="space-y-2 text-sm"><span>Priority</span>
                <select name="priority" defaultValue="medium" className={inputStyle}>
                  {priorities.map(priority => <option key={priority} value={priority}>{priority}</option>)}
                </select>
              </label>
              <label className="space-y-2 text-sm"><span>Assign active agent (optional)</span>
                <select name="agent_id" defaultValue="" className={inputStyle}>
                  <option value="">Unassigned</option>
                  {agents.items.map(agent => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
                </select>
                {agents.total > agents.items.length && <p className="text-xs text-slate-500">First 100 active agents shown.</p>}
              </label>
            </div>
            <label className="block space-y-2 text-sm"><span>Structured input (optional JSON object)</span>
              <textarea name="input_data" rows={5} className={`${inputStyle} font-mono`}
                placeholder={'{"country":"UAE","industry":"Manufacturing"}'} />
            </label>
            <p className="text-xs text-slate-400">Creating a task does not run the AI model. Execution requires a configured model and registered prompt.</p>
            <button type="submit" disabled={busy} className="rounded-lg bg-cyan-400 px-5 py-3 text-sm font-semibold text-slate-950 disabled:opacity-40">{busy ? "Saving..." : "Create task"}</button>
          </form>
        )}

        <form onSubmit={handleSearch} className="mb-6 flex flex-wrap gap-3">
          <input aria-label="Search tasks" maxLength={200} value={searchDraft}
            onChange={e => setSearchDraft(e.target.value)} className={`${inputStyle} max-w-sm`} placeholder="Search tasks..." />
          <select aria-label="Filter by task status" value={filter}
            onChange={e => { setFilter(e.target.value); setPage(1); setLoading(true); }} className={`${inputStyle} max-w-[210px]`}>
            <option value="">All statuses</option>
            {statuses.map(status => <option key={status} value={status}>{label(status)}</option>)}
          </select>
          <button type="submit" className={`${controlStyle} flex items-center gap-2`}><Search className="h-4 w-4" />Search</button>
          <button type="button" disabled={loading} onClick={refresh} className={controlStyle} aria-label="Refresh tasks"><RefreshCw className="h-4 w-4" /></button>
        </form>

        <div className="grid gap-6 xl:grid-cols-[1.1fr_1fr]">
          <section className="min-w-0 rounded-xl border border-slate-800 bg-[#111c2e] p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="font-semibold text-white">Task records</h2>
              <span className="text-xs text-slate-400">{tasks ? `${tasks.total} accessible` : "â€”"}</span>
            </div>
            {loading && <p className="py-3 text-sm text-slate-400">Loading tasks...</p>}
            {!loading && tasks?.items.length === 0 && <p className="rounded-lg border border-dashed border-slate-700 py-8 text-center text-sm text-slate-400">No matching tasks. Create a business objective to get started.</p>}
            <div className="space-y-3">
              {tasks?.items.map(task => (
                <button key={task.id} type="button" disabled={busy} onClick={() => selectTask(task.id)}
                  className={`w-full rounded-lg border p-4 text-left hover:border-cyan-400 disabled:opacity-50 ${selectedId === task.id ? "border-cyan-500 bg-cyan-400/5" : "border-slate-800 bg-[#0d1625]"}`}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-white">{task.title}</span>{statusBadge(task.status)}
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-400">
                    <span className="capitalize">{task.priority} priority</span>
                    <span className="flex items-center gap-1"><Bot className="h-3 w-3" />{agentName(task.agent_id)}</span>
                    <span className="flex items-center gap-1"><Clock className="h-3 w-3" />{new Date(task.created_at).toLocaleDateString()}</span>
                  </div>
                </button>
              ))}
            </div>
            {tasks && (
              <div className="mt-5 flex items-center justify-center gap-4 text-sm">
                <button aria-label="Previous page" className={controlStyle} disabled={page <= 1 || loading}
                  onClick={() => { setLoading(true); setPage(page - 1); }}><ChevronLeft className="h-4 w-4" /></button>
                <span>Page {page} of {Math.max(1, tasks.total_pages)}</span>
                <button aria-label="Next page" className={controlStyle} disabled={page >= tasks.total_pages || loading}
                  onClick={() => { setLoading(true); setPage(page + 1); }}><ChevronRight className="h-4 w-4" /></button>
              </div>
            )}
          </section>

          <section className="min-w-0 rounded-xl border border-slate-800 bg-[#111c2e] p-5">
            <h2 className="mb-5 font-semibold text-white">Execution details</h2>
            {!selectedId && <p className="rounded-lg border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">Select a task to view its details, permitted operations and recorded results.</p>}
            {detailLoading && <p className="text-sm text-slate-400">Loading details...</p>}

            {detail && (
              <div className="space-y-5">
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="text-lg font-semibold text-white">{detail.title}</h3>{statusBadge(detail.status)}</div>
                  <p className="mt-2 whitespace-pre-wrap text-sm text-slate-400">{detail.description || "No description supplied."}</p>
                </div>
                <dl className="grid grid-cols-2 gap-3 rounded-lg bg-[#0a101c] p-4 text-sm">
                  <div><dt className="text-xs text-slate-500">Priority</dt><dd className="mt-1 capitalize">{detail.priority}</dd></div>
                  <div><dt className="text-xs text-slate-500">Retry count</dt><dd className="mt-1">{detail.retry_count}</dd></div>
                  <div className="col-span-2"><dt className="text-xs text-slate-500">Assigned agent</dt><dd className="mt-1 break-all">{agentName(detail.agent_id)}</dd></div>
                  <div><dt className="text-xs text-slate-500">Started</dt><dd className="mt-1">{detail.started_at ? new Date(detail.started_at).toLocaleString() : "â€”"}</dd></div>
                  <div><dt className="text-xs text-slate-500">Completed</dt><dd className="mt-1">{detail.completed_at ? new Date(detail.completed_at).toLocaleString() : "â€”"}</dd></div>
                </dl>

                {detail.status === "pending" && (
                  <div className="space-y-3">
                    <label className="block space-y-2 text-sm"><span>Assign active agent</span>
                      <select value={assignedAgent} onChange={e => setAssignedAgent(e.target.value)} className={inputStyle} disabled={busy || detailLoading}>
                        <option value="">Choose agent</option>
                        {detail.agent_id && !agents.items.some(a => a.id === detail.agent_id) &&
                          <option value={detail.agent_id}>{detail.agent_id} (current assignment)</option>}
                        {agents.items.map(agent => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
                      </select>
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button disabled={busy || detailLoading || !assignedAgent || !agents.items.some(a => a.id === assignedAgent)}
                        onClick={() => changeTask("assign")} className={controlStyle}>Assign</button>
                      {detail.agent_id && <button disabled={busy || detailLoading} onClick={() => changeTask("unassign")} className={controlStyle}>Remove assignment</button>}
                      <button disabled={busy || detailLoading || !detail.agent_id} onClick={() => changeTask("queue")} className="rounded-lg bg-cyan-400 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-40">Queue task</button>
                    </div>
                  </div>
                )}

                <div>
                  <h4 className="mb-2 flex items-center gap-2 text-sm font-medium"><FileJson className="h-4 w-4 text-cyan-400" />Input data</h4>
                  <pre className="max-h-60 overflow-auto whitespace-pre-wrap break-all rounded-lg bg-[#0a101c] p-3 text-xs text-slate-300">{detail.input_data ? JSON.stringify(detail.input_data, null, 2) : "No structured input."}</pre>
                </div>

                {detail.status === "queued" && (
                  <div className="space-y-3 rounded-lg border border-cyan-500/20 bg-cyan-400/5 p-4">
                    <p className="text-sm text-slate-300">Execution uses the assigned agent, configured AI provider and registered prompt. Check those settings before running.</p>
                    <button disabled={busy || detailLoading} onClick={() => changeTask("execute")} className="flex items-center gap-2 rounded-lg bg-cyan-400 px-4 py-3 text-sm font-semibold text-slate-950 disabled:opacity-40">
                      <Play className="h-4 w-4" />{busy ? "Operation in progress..." : "Execute task"}
                    </button>
                  </div>
                )}

                {detail.status === "running" && <p className="rounded-lg bg-cyan-500/10 p-3 text-sm text-cyan-300">Execution is in progress. Use Refresh to check the persisted state.</p>}

                {detail.error_message && <p className="whitespace-pre-wrap break-words rounded-lg bg-red-500/10 p-3 text-sm text-red-400">{detail.error_message}</p>}

                <div>
                  <h4 className="mb-2 text-sm font-medium">Recorded execution output</h4>
                  <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-all rounded-lg bg-[#0a101c] p-4 text-xs text-slate-200">{detail.output_data ? JSON.stringify(detail.output_data, null, 2) : "No output recorded yet."}</pre>
                </div>

                {detail.status === "awaiting_approval" && (
                  <div className="space-y-3 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4">
                    <h4 className="flex items-center gap-2 text-sm font-semibold text-amber-300"><ShieldCheck className="h-4 w-4" />Human approval required</h4>
                    <p className="text-xs text-slate-400">Review the recorded output before deciding. Rejection requires comments.</p>
                    <label className="block space-y-2 text-sm"><span>Review comments</span>
                      <textarea value={comments} onChange={e => setComments(e.target.value)} rows={3} maxLength={2000} className={inputStyle} />
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button disabled={busy || detailLoading || !detail.output_data} onClick={() => changeTask("approve")}
                        className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-40">Approve reviewed output</button>
                      <button disabled={busy || detailLoading || !comments.trim()} onClick={() => changeTask("reject")}
                        className="rounded-lg border border-red-500/40 px-4 py-2 text-sm text-red-400 disabled:opacity-40">Reject</button>
                    </div>
                  </div>
                )}

                {detail.status === "failed" && <button disabled={busy || detailLoading} onClick={() => changeTask("retry")} className={controlStyle}>Retry task (re-queue)</button>}

                {["pending", "queued"].includes(detail.status) && (
                  <div className="space-y-2 border-t border-slate-800 pt-4">
                    <label className="block space-y-2 text-sm"><span>Cancellation reason</span>
                      <input value={reason} onChange={e => setReason(e.target.value)} maxLength={1000} className={inputStyle} placeholder="Reason for cancelling" />
                    </label>
                    <button disabled={busy || detailLoading || !reason.trim()} onClick={() => changeTask("cancel")}
                      className="rounded-lg border border-slate-700 px-3 py-2 text-sm text-red-400 disabled:opacity-40">Cancel task</button>
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      </div>
    </main>
  );
}
