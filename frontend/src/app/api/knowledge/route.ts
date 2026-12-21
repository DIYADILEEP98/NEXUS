import { NextRequest } from "next/server";
import {
  AUTH_COOKIE,
  authJson,
  validOrigin,
} from "@/lib/server-auth";

const routes = {
  stats: "knowledge/stats",
  documents: "knowledge/documents",
  search: "knowledge/search",
  ask: "rag/ask",
  upload: "knowledge/upload",
};

type Action = keyof typeof routes;

async function handle(request: NextRequest, action: Action) {
  const token = request.cookies.get(AUTH_COOKIE)?.value;
  const base = process.env.NEXUS_API_BASE_URL;

  if (!token) {
    return authJson({ error: "Please sign in again." }, 401);
  }

  if (!base) {
    return authJson({ error: "Backend URL missing." }, 503);
  }

  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
  };

  let body: BodyInit | undefined;
  let suffix = "";

  try {
    if (action === "documents") {
      const offset = Number(
        request.nextUrl.searchParams.get("offset") || "0"
      );

      if (!Number.isSafeInteger(offset) || offset < 0) {
        return authJson({ error: "Invalid offset." }, 400);
      }

      suffix = `?limit=20&offset=${offset}`;
    }

    if (action === "upload") {
      const size = Number(request.headers.get("content-length"));

      if (size > 11 * 1024 * 1024) {
        return authJson({ error: "File too large." }, 413);
      }

      const data = await request.formData();
      const file = data.get("file");
      const department = data.get("department");

      if (!(file instanceof File) || !file.size) {
        return authJson({ error: "Select a valid file." }, 400);
      }

      const pdf = /\.pdf$/i.test(file.name);
      const txt = /\.txt$/i.test(file.name);

      if (!pdf && !txt) {
        return authJson({ error: "Use PDF or TXT files." }, 400);
      }

      if (file.size > (pdf ? 10 : 2) * 1024 * 1024) {
        return authJson({ error: "File exceeds size limit." }, 413);
      }

      const form = new FormData();
      form.append("file", file);
      form.append(
        "department",
        typeof department === "string"
          ? department.trim() || "General"
          : "General"
      );

      body = form;
    }

    if (action === "search" || action === "ask") {
      const data = await request.json();

      if (
        typeof data?.query !== "string" ||
        data.query.trim().length < 3 ||
        data.query.trim().length > 2000
      ) {
        return authJson({ error: "Enter a valid question." }, 400);
      }

      headers["Content-Type"] = "application/json";

      body = JSON.stringify({
        query: data.query.trim(),
        top_k: 5,
        minimum_similarity: 0.3,
        department:
          typeof data.department === "string"
            ? data.department.trim() || null
            : null,
      });
    }
  } catch {
    return authJson({ error: "Invalid request data." }, 400);
  }

  try {
    const response = await fetch(
      `${base.replace(/\/+$/, "")}/api/v1/${routes[action]}${suffix}`,
      {
        method: request.method,
        headers,
        body,
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(240000),
      }
    );

    if (!response.ok) {
      const messages: Record<number, string> = {
        400: "Invalid document or request.",
        401: "Session expired. Please sign in again.",
        403: "You do not have permission.",
        409: "Document conflict. Check existing documents.",
        413: "Document exceeds the upload limit.",
        422: "Document or input validation failed.",
        429: "Too many requests. Please wait.",
        503: "AI or database service unavailable.",
      };

      return authJson(
        { error: messages[response.status] || "Knowledge request failed." },
        response.status
      );
    }

    return authJson(await response.json());
  } catch {
    return authJson(
      { error: "Backend unavailable or request timed out." },
      503
    );
  }
}

export async function GET(request: NextRequest) {
  const action = request.nextUrl.searchParams.get("action");

  if (action !== "stats" && action !== "documents") {
    return authJson({ error: "Invalid action." }, 400);
  }

  return handle(request, action);
}

export async function POST(request: NextRequest) {
  if (!validOrigin(request)) {
    return authJson({ error: "Invalid request origin." }, 403);
  }

  const action = request.nextUrl.searchParams.get("action");

  if (
    action !== "upload" &&
    action !== "search" &&
    action !== "ask"
  ) {
    return authJson({ error: "Invalid action." }, 400);
  }

  return handle(request, action);
}
