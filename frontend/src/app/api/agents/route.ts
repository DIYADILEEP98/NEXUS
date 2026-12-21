import type { NextRequest } from "next/server";

import {
  AUTH_COOKIE,
  authJson,
  validOrigin,
} from "@/lib/server-auth";
import { agentFetch, agentError } from "@/lib/server-agents";

export async function GET(request: NextRequest) {
  const token = request.cookies.get(AUTH_COOKIE)?.value;
  if (!token) return agentError(401);

  const page = Number(request.nextUrl.searchParams.get("page") || 1);
  const search = request.nextUrl.searchParams.get("search") || "";

  if (!Number.isSafeInteger(page) || page < 1 || search.length > 200) {
    return agentError(422);
  }
  const params = new URLSearchParams({ page: String(page), page_size: "12" });
  if (search.trim()) params.set("search", search.trim());

  try {
    const response = await agentFetch(token, `?${params.toString()}`);
    if (!response.ok) return agentError(response.status);
    const data = await response.json();

    if (!data || !Array.isArray(data.items) ||
        !Number.isFinite(data.total) || !Number.isFinite(data.total_pages)) {
      return agentError(502);
    }
    return authJson(data);
  } catch {
    return agentError(503);
  }
}

export async function POST(request: NextRequest) {
  if (!validOrigin(request)) return agentError(403);
  const token = request.cookies.get(AUTH_COOKIE)?.value;
  if (!token) return agentError(401);

  const body = await request.json().catch(() => null);
  if (!body || typeof body.name !== "string" ||
      !body.name.trim() || body.name.length > 150) {
    return agentError(422);
  }

  const optionalFields = {
    department: 100,
    description: 5000,
    model_provider: 100,
    model_name: 150,
    system_prompt: 20000,
  };
  for (const [key, maxLength] of Object.entries(optionalFields)) {
    if (body[key] !== undefined &&
        (typeof body[key] !== "string" || body[key].length > maxLength)) {
      return agentError(422);
    }
  }

  const payload = {
    name: body.name.trim(),
    agent_type: "research",
    department: body.department?.trim() || null,
    description: body.description?.trim() || null,
    model_provider: body.model_provider?.trim() || null,
    model_name: body.model_name?.trim() || null,
    system_prompt: body.system_prompt?.trim() || null,
    temperature: 0.3,
    max_steps: 10,
    requires_approval: true,
  };

  try {
    const response = await agentFetch(token, "", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) return agentError(response.status);
    return authJson({ created: true }, 201);
  } catch {
    return agentError(503);
  }
}

export async function PATCH(request: NextRequest) {
  if (!validOrigin(request)) return agentError(403);
  const token = request.cookies.get(AUTH_COOKIE)?.value;
  if (!token) return agentError(401);

  const body = await request.json().catch(() => null);
  const uuidPattern =
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

  if (!body || typeof body.id !== "string" ||
      !uuidPattern.test(body.id) ||
      !["activate", "deactivate"].includes(body.action)) {
    return agentError(422);
  }

  try {
    const response = await agentFetch(token, `/${body.id}/${body.action}`, {
      method: "POST",
    });
    if (!response.ok) return agentError(response.status);
    return authJson({ updated: true });
  } catch {
    return agentError(503);
  }
}
