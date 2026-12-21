import { Suspense } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import KnowledgeManager from "@/components/knowledge/knowledge-manager";
import { AUTH_COOKIE, authFetch } from "@/lib/server-auth";

async function ProtectedKnowledge() {
  const token = (await cookies()).get(AUTH_COOKIE)?.value;
  if (!token) redirect("/login");
  let response: Response;
  try {
    response = await authFetch("me", { headers: { Authorization: `Bearer ${token}` } });
  } catch {
    return <main className="p-10 text-red-400">NEXUS backend unavailable.</main>;
  }
  if (response.status === 401 || response.status === 403) redirect("/login");
  if (!response.ok) return <main className="p-10 text-red-400">Unable to verify your session.</main>;
  const user = await response.json();
  if (!user.is_active || !user.is_verified) redirect("/login");
  return <KnowledgeManager />;
}

export default function KnowledgePage() {
  return (
    <Suspense fallback={<main className="p-10">Verifying NEXUS session...</main>}>
      <ProtectedKnowledge />
    </Suspense>
  );
}

