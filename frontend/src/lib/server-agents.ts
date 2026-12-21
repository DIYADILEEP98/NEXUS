import "server-only";

import { authJson } from "@/lib/server-auth";

export async function agentFetch(
  token: string,
  suffix = "",
  options: RequestInit = {}
) {
  const baseUrl = process.env.NEXUS_API_BASE_URL;
  if (!baseUrl) throw new Error("Backend URL not configured");

  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);

  return fetch(
    `${baseUrl.replace(/\/+$/, "")}/api/v1/agents${suffix}`,
    {
      ...options,
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    }
  );
}

export function agentError(status: number) {
  const messages: Record<number, string> = {
    401: "Your session has expired. Sign in again.",
    403: "You do not have permission for this operation.",
    404: "Agent not found.",
    409: "The agent cannot perform this operation in its current state.",
    422: "Invalid agent configuration.",
    503: "Agent service unavailable.",
  };

  return authJson(
    { message: messages[status] || "Unable to complete the agent operation." },
    status >= 400 && status <= 599 ? status : 502
  );
}
