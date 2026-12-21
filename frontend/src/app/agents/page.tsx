import { Suspense } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import AgentManager from "@/components/agent-manager";
import { AUTH_COOKIE, authFetch } from "@/lib/server-auth";

async function ProtectedAgents() {
  const cookieStore = await cookies();
  const token = cookieStore.get(AUTH_COOKIE)?.value;

  if (!token) redirect("/login");

  let response: Response;
  try {
    response = await authFetch("me", {
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    return <main className="p-10 text-red-400">Backend unavailable.</main>;
  }

  if (response.status === 401 || response.status === 403) redirect("/login");

  if (!response.ok) {
    return <main className="p-10 text-red-400">Unable to verify your session.</main>;
  }

  return <AgentManager />;
}

export default function AgentsPage() {
  return (
    <Suspense fallback={<main className="p-10">Verifying your session...</main>}>
      <ProtectedAgents />
    </Suspense>
  );
}
