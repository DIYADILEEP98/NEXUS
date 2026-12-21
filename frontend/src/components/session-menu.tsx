"use client";
import { useState } from "react";
import { UserCircle, LogOut } from "lucide-react";

export default function SessionMenu({ fullName, role }: { fullName: string; role: string }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function logout() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/auth/logout", { method: "POST" });
      if (!response.ok) {
        setError("Logout failed. Please retry.");
        return;
      }
      window.location.assign("/login");
    } catch {
      setError("Unable to connect to backend.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <UserCircle className="h-8 w-8 text-cyan-400" />
        <div>
          <p className="text-sm font-semibold text-white">{fullName}</p>
          <p className="text-xs uppercase text-slate-400">{role}</p>
        </div>
        <button onClick={logout} disabled={loading}
          className="flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs hover:bg-slate-800 disabled:opacity-50">
          <LogOut className="h-4 w-4" />{loading ? "Signing out..." : "Sign out all sessions"}
        </button>
      </div>
      {error && <p role="alert" className="mt-2 text-xs text-red-400">{error}</p>}
    </div>
  );
}
