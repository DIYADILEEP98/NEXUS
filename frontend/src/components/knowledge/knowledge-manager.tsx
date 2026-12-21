"use client";

import {
  useState,
  useEffect,
  useCallback,
} from "react";

import {
  BookOpen,
  Database,
  FileText,
  BrainCircuit,
  Upload,
  Search,
  Sparkles,
  RefreshCw,
  LoaderCircle,
  Quote,
} from "lucide-react";

import NexusShell from "@/components/nexus-shell";

type Stats = {
  total_documents: number;
  total_chunks: number;
  embedding_model: string;
  embedding_dimensions: number;
};

type DocumentItem = {
  id: string;
  source: string;
  department: string | null;
  total_chunks: number;
  status: string;
  created_at: string;
};

type Citation = {
  source: string;
  quote?: string;
  content?: string;
  page_number: number | null;
  similarity: number;
  chunk_id: string;
};

type Answer = {
  answer: string;
  status: string;
  model: string;
  latency_ms: number;
  citations: Citation[];
};

type Library = {
  total_documents: number;
  documents: DocumentItem[];
};

const panel =
  "rounded-2xl border border-slate-800 bg-[#111c2d] p-6";

const field =
  "w-full rounded-xl border border-slate-700 bg-[#080f1b] p-3 text-sm text-white outline-none focus:border-cyan-400";

const button =
  "flex items-center justify-center gap-2 rounded-xl bg-cyan-400 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-cyan-300 disabled:opacity-50";

const departments = [
  "General",
  "Finance",
  "Human Resources",
  "Sales",
  "Operations",
  "Information Technology",
  "Marketing",
];

async function api<T>(action: string, options?: RequestInit): Promise<T> {
  const response = await fetch(
    `/api/knowledge?action=${action}`,
    { ...options, cache: "no-store" }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || "Request failed.");
  }

  return data as T;
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Request failed.";
}

export default function KnowledgeManager() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);

  const [query, setQuery] = useState("");
  const [department, setDepartment] = useState("General");
  const [filter, setFilter] = useState("");

  const [answer, setAnswer] = useState<Answer | null>(null);
  const [results, setResults] = useState<Citation[]>([]);

  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async (start: number) => {
    const [summary, library] = await Promise.all([
      api<Stats>("stats"),
      api<Library>(`documents&offset=${start}`),
    ]);

    setStats(summary);
    setDocuments(library.documents);
    setTotal(library.total_documents);
    setOffset(start);
  }, []);

  useEffect(() => {
    refresh(0).catch((e) => setError(errorText(e)));
  }, [refresh]);

  async function load(start: number) {
    setBusy("refresh");
    setError("");

    try {
      await refresh(start);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy("");
    }
  }

  async function upload(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const form = event.currentTarget;
    const data = new FormData(form);

    setBusy("upload");
    setError("");
    setNotice("");

    try {
      await api("upload", {
        method: "POST",
        body: data,
      });

      form.reset();
      setDepartment("General");
      setNotice("Document processed. Check the library below.");
      await refresh(0);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy("");
    }
  }

  async function run(mode: "ask" | "search") {
    if (query.trim().length < 3) {
      setError("Enter a question of at least three characters.");
      return;
    }

    setBusy(mode);
    setError("");
    setNotice("");
    setResults([]);
    setAnswer(null);

    const options = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        department: filter || null,
      }),
    };

    try {
      if (mode === "ask") {
        const data = await api<Answer>("ask", options);
        setAnswer(data);
        setResults(data.citations || []);
      } else {
        const data = await api<{ results: Citation[] }>(
          "search",
          options
        );

        setResults(data.results);

        if (!data.results.length) {
          setNotice("No matching passages found.");
        }
      }
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy("");
    }
  }

  const cards = [
    {
      title: "Indexed documents",
      value: stats?.total_documents ?? "-",
      icon: FileText,
      color: "text-cyan-400",
    },
    {
      title: "Knowledge chunks",
      value: stats?.total_chunks ?? "-",
      icon: Database,
      color: "text-blue-400",
    },
    {
      title: "Vector dimensions",
      value: stats?.embedding_dimensions ?? "-",
      icon: BrainCircuit,
      color: "text-violet-400",
    },
    {
      title: "Embedding model",
      value: stats?.embedding_model ?? "-",
      icon: Sparkles,
      color: "text-emerald-400",
    },
  ];

  return (
    <NexusShell current="/knowledge">
      <main className="mx-auto max-w-[1600px] space-y-6 p-5 lg:p-9">

        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="flex items-center gap-3 text-3xl font-bold">
              <BookOpen className="text-cyan-400" />
              Knowledge Intelligence
            </h1>

            <p className="mt-2 text-sm text-slate-400">
              Search enterprise documents and review AI answers with sources.
            </p>
          </div>

          <button
            className="flex items-center gap-2 rounded-xl border border-slate-700 px-4 py-3"
            onClick={() => load(offset)}
            disabled={!!busy}
          >
            <RefreshCw size={17} />
            Refresh
          </button>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {cards.map((card) => (
            <div key={card.title} className={panel}>
              <div className="flex items-center justify-between">
                <span className="text-sm text-slate-400">
                  {card.title}
                </span>
                <card.icon size={22} className={card.color} />
              </div>

              <div className="mt-5 break-words text-2xl font-bold">
                {card.value}
              </div>
            </div>
          ))}
        </div>

        {error && (
          <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-red-400">
            {error}
          </div>
        )}

        {notice && (
          <div role="status" className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-4 text-cyan-300">
            {notice}
          </div>
        )}

        <div className="grid gap-5 xl:grid-cols-3">

          <section className={`${panel} xl:col-span-2`}>
            <h2 className="mb-2 flex items-center gap-2 text-xl font-semibold">
              <Sparkles className="text-cyan-400" />
              AI Knowledge Assistant
            </h2>

            <p className="mb-5 text-sm text-slate-400">
              Ask questions using indexed company documents.
            </p>

            <select
              aria-label="Filter department"
              className={field}
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value);
                setAnswer(null);
                setResults([]);
              }}
              disabled={!!busy}
            >
              <option value="">All departments</option>
              {departments.map((d) => (
                <option key={d}>{d}</option>
              ))}
            </select>

            <textarea
              className={`${field} mt-4 min-h-32`}
              placeholder="What purchases require CFO approval?"
              aria-label="Knowledge question"
              value={query}
              maxLength={2000}
              disabled={!!busy}
              onChange={(e) => {
                setQuery(e.target.value);
                setAnswer(null);
                setResults([]);
              }}
            />

            <div className="mt-4 flex flex-wrap gap-3">

              <button
                className={button}
                disabled={!!busy}
                onClick={() => run("ask")}
              >
                {busy === "ask"
                  ? <LoaderCircle className="animate-spin" size={18} />
                  : <Sparkles size={18} />}
                {busy === "ask" ? "Generating..." : "Ask AI"}
              </button>

              <button
                disabled={!!busy}
                onClick={() => run("search")}
                className="flex items-center gap-2 rounded-xl border border-slate-700 px-5 py-3 text-sm hover:bg-slate-800"
              >
                <Search size={18} />
                {busy === "search" ? "Searching..." : "Semantic Search"}
              </button>

            </div>

            {answer && (
              <div className="mt-6 rounded-xl border border-cyan-500/20 bg-[#0b1524] p-5">

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h3 className="font-semibold text-cyan-400">
                    AI Response
                  </h3>

                  <span className="text-xs text-slate-400">
                    {answer.model} · {Math.round(answer.latency_ms)} ms
                  </span>
                </div>

                <p className="mt-4 whitespace-pre-wrap leading-7 text-slate-200">
                  {answer.answer}
                </p>

                <div className="mt-4 text-sm">
                  {answer.status === "citations_verified" &&
                  answer.citations.length > 0 ? (
                    <span className="text-emerald-400">
                      Source quotations verified
                    </span>
                  ) : (
                    <span className="text-amber-400">
                      Insufficient supporting evidence
                    </span>
                  )}
                </div>

                <p className="mt-2 text-xs text-slate-400">
                  Human review required before business use.
                </p>

              </div>
            )}

            {results.length > 0 && (
              <div className="mt-6 space-y-4">

                <h3 className="font-semibold">
                  {answer ? "Source citations" : "Retrieved passages"}
                  {" "}({results.length})
                </h3>

                {results.map((item, index) => (
                  <article
                    key={`${item.chunk_id}-${index}`}
                    className="rounded-xl border border-slate-700 bg-[#0b1524] p-4"
                  >
                    <div className="flex flex-wrap justify-between gap-2">

                      <span className="flex items-center gap-2 text-sm font-semibold text-cyan-400">
                        <Quote size={16} />
                        {item.source}
                      </span>

                      <span className="text-xs text-slate-400">
                        Similarity {item.similarity.toFixed(3)}
                      </span>

                    </div>

                    {item.page_number != null && (
                      <p className="mt-2 text-xs text-slate-400">
                        Page {item.page_number}
                      </p>
                    )}

                    <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-slate-300">
                      {item.quote || item.content}
                    </p>

                  </article>
                ))}

              </div>
            )}

          </section>

          <section className={panel}>
            <h2 className="flex items-center gap-2 text-xl font-semibold">
              <Upload className="text-cyan-400" />
              Upload Document
            </h2>

            <p className="mt-3 text-sm text-slate-400">
              Add documents to the enterprise knowledge base.
            </p>

            <form onSubmit={upload} className="mt-6 space-y-5">

              <label className="block text-sm">
                Department
                <select
                  className={`${field} mt-2`}
                  name="department"
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                >
                  {departments.map((d) => (
                    <option key={d}>{d}</option>
                  ))}
                </select>
              </label>

              <label className="block rounded-xl border-2 border-dashed border-slate-700 p-5 text-center">

                <FileText className="mx-auto mb-4 text-cyan-400" size={36} />

                <span className="text-sm text-slate-300">
                  Select a document
                </span>

                <input
                  required
                  type="file"
                  name="file"
                  accept=".pdf,.txt"
                  className="mt-4 block w-full text-xs text-slate-400 file:mr-2 file:rounded-lg file:bg-slate-700 file:px-3 file:py-2 file:text-white"
                />

              </label>

              <p className="text-xs text-slate-400">
                PDF up to 10 MB · TXT up to 2 MB
              </p>

              <button
                type="submit"
                disabled={!!busy}
                className={`${button} w-full`}
              >
                {busy === "upload"
                  ? <LoaderCircle className="animate-spin" size={18} />
                  : <Upload size={18} />}
                {busy === "upload" ? "Indexing..." : "Upload and index"}
              </button>

            </form>
          </section>

        </div>

        <section className={panel}>

          <div className="mb-5 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-xl font-semibold">
              <Database className="text-cyan-400" />
              Document Library
            </h2>

            <span className="text-sm text-slate-400">
              {total} documents
            </span>
          </div>

          <div className="overflow-x-auto">

            <table className="w-full text-left text-sm">

              <thead className="text-slate-400">
                <tr>
                  <th className="p-3">Document</th>
                  <th className="p-3">Department</th>
                  <th className="p-3">Chunks</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Uploaded</th>
                </tr>
              </thead>

              <tbody>
                {documents.map((doc) => (
                  <tr
                    key={doc.id}
                    className="border-t border-slate-800 hover:bg-slate-800/40"
                  >
                    <td className="p-3 font-medium">{doc.source}</td>
                    <td className="p-3 text-slate-400">
                      {doc.department || "General"}
                    </td>
                    <td className="p-3">{doc.total_chunks}</td>
                    <td className="p-3 text-cyan-400">{doc.status}</td>
                    <td className="p-3 text-slate-400">
                      {new Date(doc.created_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>

            </table>

            {!documents.length && !error && (
              <p className="py-10 text-center text-slate-400">
                No documents to display.
              </p>
            )}

          </div>

          {total > 20 && (
            <div className="mt-5 flex justify-end gap-4">
              <button
                disabled={offset === 0 || !!busy}
                onClick={() => load(Math.max(0, offset - 20))}
                className="text-cyan-400 disabled:opacity-40"
              >
                Previous
              </button>

              <button
                disabled={offset + 20 >= total || !!busy}
                onClick={() => load(offset + 20)}
                className="text-cyan-400 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          )}

        </section>

      </main>
    </NexusShell>
  );
}
