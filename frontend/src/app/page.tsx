import { Suspense } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import Dashboard from "@/components/dashboard";
import { AUTH_COOKIE, authFetch } from "@/lib/server-auth";

async function ProtectedDashboard() {
  const cookieStore = await cookies();
  const token = cookieStore.get(AUTH_COOKIE)?.value;
  if (!token) redirect("/login");

  let response: Response;
  try {
    response = await authFetch("me", { headers: { Authorization: `Bearer ${token}` } });
  } catch {
    return <main className="p-10 text-red-400">NEXUS backend unavailable. Please retry.</main>;
  }
  if (response.status === 401 || response.status === 403) redirect("/login");
  if (!response.ok) return <main className="p-10 text-red-400">Unable to verify your account.</main>;

  const user = await response.json();
  if (!user.is_active || !user.is_verified) redirect("/login");

  return <Dashboard user={{ full_name: user.full_name, role: user.role }} />;
}

export default function Home() {
  return (
    <Suspense fallback={<main className="p-10">Verifying NEXUS session...</main>}>
      <ProtectedDashboard />
    </Suspense>
  );
}
