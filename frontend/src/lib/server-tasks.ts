import "server-only";
import { authJson } from "@/lib/server-auth";

export async function taskFetch(
  token: string,
  suffix = "",
  options: RequestInit = {},
  timeoutMs = 10000
) {
  const base = process.env.NEXUS_API_BASE_URL;
  if (!base) throw new Error("Backend URL not configured");
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return fetch(`${base.replace(/\/+$/, "")}/api/v1/tasks${suffix}`, {
    ...options, headers, cache: "no-store",
    signal: AbortSignal.timeout(timeoutMs),
  });
}

export function taskError(status: number, customMessage?: string) {
  const messages: Record<number, string> = {
    400: "Invalid execution configuration. Check the assigned agent, registered prompt, and prompt variables.",
    401: "Session expired. Sign in again.",
    403: "You do not have permission for this task operation.",
    404: "Task, agent, or registered prompt was not found.",
    409: "This action is not permitted in the current task state.",
    422: "Invalid task input. Review the values and JSON object.",
    503: "Task service unavailable.",
  };
  return authJson(
    { message: customMessage || messages[status] || "Unable to complete task operation." },
    status >= 400 && status <= 599 ? status : 502
  );
}

export const uuidPattern =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const taskStatuses = [
  "pending", "queued", "running", "awaiting_approval",
  "completed", "failed", "cancelled",
] as const;

export const taskPriorities = ["low", "medium", "high", "critical"] as const;
