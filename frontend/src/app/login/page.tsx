"use client";
import { useState } from "react";
import type { FormEvent } from "react";
import { Cpu, LockKeyhole, ArrowRight } from "lucide-react";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await response.json();
      if (!response.ok) {
        setError(data.message || "Login unsuccessful.");
        return;
      }
      window.location.assign("/");
    } catch {
      setError("Unable to connect to NEXUS.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden bg-[#0a101c] p-6">
      <div aria-hidden="true" className="pointer-events-none absolute -left-36 top-0 h-96 w-96 rounded-full bg-cyan-500/10 blur-[100px]" />
      <div aria-hidden="true" className="pointer-events-none absolute -right-28 bottom-0 h-96 w-96 rounded-full bg-blue-700/10 blur-[100px]" />
      <div className="relative w-full max-w-md rounded-2xl border border-slate-800 bg-[#111c2e] p-8 shadow-2xl">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-xl bg-cyan-400/10">
            <Cpu className="h-8 w-8 text-cyan-400" />
          </div>
          <h1 className="text-3xl font-bold tracking-[0.18em] text-white">NEXUS</h1>
          <p className="mt-2 text-sm text-slate-400">Enterprise AI Platform</p>
        </div>
        <h2 className="mb-6 text-xl font-semibold text-white">Sign in to your workspace</h2>
        <form onSubmit={handleLogin} className="space-y-5">
          <div>
            <label htmlFor="email" className="mb-2 block text-sm">Email address</label>
            <input id="email" type="email" autoComplete="username" maxLength={254} required
              value={email} onChange={(event) => setEmail(event.target.value)}
              placeholder="you@company.com"
              className="w-full rounded-lg border border-slate-700 bg-[#0a101c] p-3 text-white outline-none focus:border-cyan-400" />
          </div>
          <div>
            <label htmlFor="password" className="mb-2 block text-sm">Password</label>
            <input id="password" type="password" autoComplete="current-password" maxLength={128} required
              value={password} onChange={(event) => setPassword(event.target.value)}
              placeholder="Enter your password"
              className="w-full rounded-lg border border-slate-700 bg-[#0a101c] p-3 text-white outline-none focus:border-cyan-400" />
          </div>
          {error && <p role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-400">{error}</p>}
          <button type="submit" disabled={loading}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-400 p-3 font-semibold text-slate-950 transition hover:bg-cyan-300 disabled:opacity-50">
            {loading ? "Authenticating..." : "Sign in"}
            {!loading && <ArrowRight className="h-4 w-4" />}
          </button>
        </form>
        <div className="mt-8 flex items-center justify-center gap-2 text-xs text-slate-500">
          <LockKeyhole className="h-4 w-4" /> Enterprise authentication
        </div>
      </div>
    </main>
  );
}
