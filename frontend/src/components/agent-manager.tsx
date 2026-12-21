"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import { ArrowLeft, Bot, Building2, Cpu, Plus, Search, RefreshCw } from "lucide-react";

type Agent = {
  id: string;
  name: string;
  agent_type: string;
  status: string;
  department: string | null;
  model_provider: string | null;
  model_name: string | null;
  requires_approval: boolean;
  is_archived: boolean;
};

type AgentList = {
  items: Agent[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
};

const inputStyle =
  "w-full rounded-lg border border-slate-700 bg-[#0a101c] p-3 text-sm text-slate-200 outline-none focus:border-cyan-400";

const createFields = [
  { name: "name", label: "Agent name", placeholder: "Market Research Agent", maxLength: 150, required: true },
  { name: "department", label: "Department", placeholder: "Sales", maxLength: 100, required: false },
  { name: "model_provider", label: "Model provider", placeholder: "Configured provider", maxLength: 100, required: false },
  { name: "model_name", label: "Model name", placeholder: "Available model", maxLength: 150, required: false },
];

export default function AgentManager() {
  const [result, setResult] = useState<AgentList | null>(null);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [showCreate, setShowCreate] = useState(false);

  // Retrieve the user's actual, permission-scoped database records.
  useEffect(() => {
    const controller = new AbortController();

    async function loadAgents() {
      try {
        const params = new URLSearchParams({ page: String(page), search });
        const response = await fetch(`/api/agents?${params}`, {
          cache: "no-store",
          signal: controller.signal,
        });

        if (response.status === 401) {
          window.location.assign("/login");
          return;
        }
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || "Unable to load agents.");

        if (!controller.signal.aborted) {
          setResult(data);
          setError("");
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setError(error instanceof Error ? error.message : "Unable to load agents.");
          setResult(null);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    loadAgents();
    return () => controller.abort();
  }, [page, search, revision]);

  function refresh() {
    setLoading(true);
    setRevision((value) => value + 1);
  }

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPage(1);
    setSearch(searchInput.trim());
    refresh();
  }

  async function createAgent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    setBusy(true);
    setError("");
    setMessage("");

    try {
      const response = await fetch("/api/agents", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(formData)),
      });

      if (response.status === 401) {
        window.location.assign("/login");
        return;
      }
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || "Agent creation failed.");

      form.reset();
      setShowCreate(false);
      setSearchInput("");
      setSearch("");
      setPage(1);
      setMessage("Agent created successfully.");
      refresh();
    } catch (error) {
      setError(error instanceof Error ? error.message : "Agent creation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function changeStatus(id: string, action: "activate" | "deactivate") {
    setBusy(true);
    setError("");
    setMessage("");

    try {
      const response = await fetch("/api/agents", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id, action }),
      });

      if (response.status === 401) {
        window.location.assign("/login");
        return;
      }
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || "Agent update failed.");
      setMessage("Agent status updated successfully.");
      refresh();
    } catch (error) {
      setError(error instanceof Error ? error.message : "Agent update failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#0a101c] p-6 text-slate-200 lg:p-10">
      <div className="mx-auto max-w-[1440px]">
        <Link href="/" className="mb-8 flex w-fit items-center gap-2 text-sm text-slate-400 hover:text-cyan-400">
          <ArrowLeft className="h-4 w-4" />
          Command Center
        </Link>

        <div className="mb-8 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold text-white">AI Agents</h1>
            <p className="mt-2 text-sm text-slate-400">Create, manage and configure enterprise agents.</p>
          </div>
          <button
            onClick={() => setShowCreate(!showCreate)}
            disabled={busy}
            className="flex items-center gap-2 rounded-lg bg-cyan-400 px-4 py-3 text-sm font-semibold text-slate-950 disabled:opacity-50"
          >
            <Plus className="h-4 w-4" />
            {showCreate ? "Close form" : "Create Agent"}
          </button>
        </div>

        {error && (
          <div role="alert" className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
            {error}
          </div>
        )}
        {message && (
          <div role="status" className="mb-5 rounded-lg bg-emerald-500/10 p-4 text-sm text-emerald-400">
            {message}
          </div>
        )}

        {showCreate && (
          <form onSubmit={createAgent} className="mb-8 space-y-5 rounded-xl border border-slate-800 bg-[#111c2e] p-6">
            <h2 className="text-xl font-semibold">Create Research Agent</h2>
            <div className="grid gap-4 md:grid-cols-2">
              {createFields.map((field) => (
                <label key={field.name} className="space-y-2 text-sm">
                  <span>{field.label}</span>
                  <input
                    name={field.name}
                    required={field.required}
                    maxLength={field.maxLength}
                    placeholder={field.placeholder}
                    className={inputStyle}
                  />
                </label>
              ))}
            </div>
            <label className="block space-y-2 text-sm">
              <span>Description</span>
              <textarea name="description" maxLength={5000} rows={3}
                placeholder="Describe what this agent does" className={inputStyle} />
            </label>
            <label className="block space-y-2 text-sm">
              <span>System instructions</span>
              <textarea name="system_prompt" maxLength={20000} rows={4}
                placeholder="Define the agent's responsibilities" className={inputStyle} />
            </label>
            <p className="text-xs text-slate-400">Human approval is enabled for new agents.</p>
            <button
              type="submit"
              disabled={busy}
              className="rounded-lg bg-cyan-400 px-5 py-3 text-sm font-semibold text-slate-950 disabled:opacity-50"
            >
              {busy ? "Saving..." : "Save Agent"}
            </button>
          </form>
        )}

        <form onSubmit={handleSearch} className="mb-6 flex flex-wrap gap-3">
          <input
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            maxLength={200}
            aria-label="Search agents"
            placeholder="Search agents..."
            className={`${inputStyle} max-w-md`}
          />
          <button type="submit" className="flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-3 text-sm">
            <Search className="h-4 w-4" /> Search
          </button>
          <button type="button" onClick={refresh} disabled={loading} aria-label="Refresh agents" className="rounded-lg border border-slate-700 p-3 disabled:opacity-50">
            <RefreshCw className="h-5 w-5" />
          </button>
        </form>

        <p className="mb-5 text-sm text-slate-400">
          {result ? `${result.total} accessible agents` : "Agent records"}
        </p>

        {loading && <p className="py-6 text-slate-400">Loading agents...</p>}

        {!loading && result?.items.length === 0 && (
          <div className="rounded-xl border border-slate-800 p-10 text-center">
            <Bot className="mx-auto mb-4 h-12 w-12 text-slate-600" />
            <p>No agents found.</p>
            <p className="mt-2 text-sm text-slate-500">Create an agent or change your search.</p>
          </div>
        )}

        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {result?.items.map((agent) => {
            const status = agent.status.toLowerCase();
            return (
              <article key={agent.id} className="rounded-xl border border-slate-800 bg-[#111c2e] p-6">
                <div className="mb-5 flex items-start justify-between gap-3">
                  <Bot className="h-9 w-9 text-cyan-400" />
                  <span className={status === "active"
                    ? "rounded-full bg-emerald-500/10 px-3 py-1 text-xs text-emerald-400"
                    : "rounded-full bg-slate-800 px-3 py-1 text-xs text-slate-400"}>
                    {agent.status}
                  </span>
                </div>
                <h2 className="break-words text-lg font-semibold text-white">{agent.name}</h2>
                <p className="mt-1 text-sm capitalize text-cyan-400">{agent.agent_type}</p>
                <div className="mt-5 space-y-3 text-sm text-slate-400">
                  <div className="flex items-center gap-2"><Building2 className="h-4 w-4 shrink-0" />{agent.department || "No department"}</div>
                  <div className="flex items-center gap-2 break-all"><Cpu className="h-4 w-4 shrink-0" />{agent.model_name || "Model not configured"}</div>
                  <p>Approval: {agent.requires_approval ? "Required" : "Not required"}</p>
                </div>
                {["active", "inactive"].includes(status) && (
                  <div className="mt-6 border-t border-slate-800 pt-4">
                    <button
                      disabled={busy || loading}
                      onClick={() => changeStatus(agent.id, status === "active" ? "deactivate" : "activate")}
                      className="w-full rounded-lg border border-slate-700 p-2 text-sm hover:border-cyan-400 disabled:opacity-50"
                    >
                      {status === "active" ? "Deactivate agent" : "Activate agent"}
                    </button>
                  </div>
                )}
              </article>
            );
          })}
        </div>

        {result && (
          <div className="mt-8 flex flex-wrap items-center justify-center gap-5 text-sm">
            <button
              disabled={page <= 1 || loading}
              onClick={() => { setLoading(true); setPage(page - 1); }}
              className="rounded-lg border border-slate-700 px-4 py-2 disabled:opacity-30"
            >Previous</button>
            <span>Page {page} of {Math.max(1, result.total_pages)}</span>
            <button
              disabled={page >= result.total_pages || loading}
              onClick={() => { setLoading(true); setPage(page + 1); }}
              className="rounded-lg border border-slate-700 px-4 py-2 disabled:opacity-30"
            >Next</button>
          </div>
        )}
      </div>
    </main>
  );
}
