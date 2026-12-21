import type { NextRequest } from "next/server";
import { AUTH_COOKIE, authJson, validOrigin } from "@/lib/server-auth";
import { agentFetch } from "@/lib/server-agents";
import {
  taskFetch, taskError, taskStatuses, taskPriorities, uuidPattern,
} from "@/lib/server-tasks";

export async function GET(request: NextRequest) {
  const token = request.cookies.get(AUTH_COOKIE)?.value;
  if (!token) return taskError(401);
  const query = request.nextUrl.searchParams;

  try {
    if (query.get("view") === "agents") {
      const response = await agentFetch(token, "?page=1&page_size=100&status=active");
      if (!response.ok) return taskError(response.status);
      const data = await response.json();
      if (!data || !Array.isArray(data.items)) return taskError(502);
      return authJson({
        total: data.total,
        items: data.items.filter((item: { status: string; is_archived: boolean }) =>
          item.status.toLowerCase() === "active" && !item.is_archived),
      });
    }

    const id = query.get("id");
    if (id !== null) {
      if (!uuidPattern.test(id)) return taskError(422);
      const response = await taskFetch(token, `/${id}`);
      if (!response.ok) return taskError(response.status);
      return authJson(await response.json());
    }

    const page = Number(query.get("page") || 1);
    const search = query.get("search") || "";
    const status = query.get("status") || "";
    if (!Number.isSafeInteger(page) || page < 1 || search.length > 200 ||
        (status && !(taskStatuses as readonly string[]).includes(status))) {
      return taskError(422);
    }
    const params = new URLSearchParams({ page: String(page), page_size: "12" });
    if (search.trim()) params.set("search", search.trim());
    if (status) params.set("status", status);

    const response = await taskFetch(token, `?${params}`);
    if (!response.ok) return taskError(response.status);
    const data = await response.json();
    if (!data || !Array.isArray(data.items) ||
        !Number.isFinite(data.total) || !Number.isFinite(data.total_pages)) {
      return taskError(502);
    }
    return authJson(data);
  } catch {
    return taskError(503);
  }
}

export async function POST(request: NextRequest) {
  if (!validOrigin(request)) return taskError(403);
  const token = request.cookies.get(AUTH_COOKIE)?.value;
  if (!token) return taskError(401);
  const body = await request.json().catch(() => null);

  if (!body || typeof body.title !== "string" || !body.title.trim() ||
      body.title.length > 250 ||
      (body.description !== null && body.description !== undefined &&
        (typeof body.description !== "string" || body.description.length > 10000)) ||
      !(taskPriorities as readonly string[]).includes(body.priority) ||
      (body.agent_id !== null && body.agent_id !== undefined &&
        (typeof body.agent_id !== "string" || !uuidPattern.test(body.agent_id))) ||
      (body.input_data !== null && body.input_data !== undefined &&
        (typeof body.input_data !== "object" || Array.isArray(body.input_data)))) {
    return taskError(422);
  }

  try {
    const response = await taskFetch(token, "", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: body.title.trim(),
        description: body.description?.trim() || null,
        priority: body.priority,
        agent_id: body.agent_id || null,
        input_data: body.input_data ?? null,
      }),
    });
    if (!response.ok) return taskError(response.status);
    const created = await response.json();
    return authJson({ id: created.id, status: created.status, created: true }, 201);
  } catch {
    return taskError(503);
  }
}

export async function PATCH(request: NextRequest) {
  if (!validOrigin(request)) return taskError(403);
  const token = request.cookies.get(AUTH_COOKIE)?.value;
  if (!token) return taskError(401);
  const body = await request.json().catch(() => null);

  const actions = ["assign", "unassign", "queue", "execute", "retry", "cancel", "approve", "reject"];
  if (!body || typeof body.id !== "string" || !uuidPattern.test(body.id) ||
      typeof body.action !== "string" || !actions.includes(body.action)) {
    return taskError(422);
  }

  let payload: object | undefined;
  if (body.action === "assign") {
    if (typeof body.agent_id !== "string" || !uuidPattern.test(body.agent_id)) return taskError(422);
    payload = { agent_id: body.agent_id };
  } else if (body.action === "cancel") {
    if (typeof body.reason !== "string" || !body.reason.trim() || body.reason.length > 1000) return taskError(422);
    payload = { reason: body.reason.trim() };
  } else if (body.action === "approve" || body.action === "reject") {
    if (body.comments !== undefined && body.comments !== null &&
        (typeof body.comments !== "string" || body.comments.length > 2000)) return taskError(422);
    const comments = body.comments?.trim() || null;
    if (body.action === "reject" && !comments) return taskError(422);
    payload = { approved: body.action === "approve", comments };
  }
  const options: RequestInit = { method: "POST" };
  if (payload) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(payload);
  }

  try {
    const response = await taskFetch(
      token, `/${body.id}/${body.action}`, options,
      body.action === "execute" ? 120000 : 10000
    );
    if (!response.ok) return taskError(response.status);
    const updated = await response.json();
    return authJson({ updated: true, status: updated.status });
  } catch {
    return taskError(
      503,
      body.action === "execute"
        ? "Execution response unavailable. Refresh the task status before deciding whether to retry."
        : "Task operation response unavailable. Refresh the task before retrying."
    );
  }
}
