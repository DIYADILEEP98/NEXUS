import "server-only";
import { NextResponse } from "next/server";

export const AUTH_COOKIE = "nexus_access";

export function cookieOptions() {
  return {
    httpOnly: true,
    secure: process.env.NEXUS_APP_ORIGIN?.startsWith("https://") ?? false,
    sameSite: "strict" as const,
    path: "/",
  };
}

export function validOrigin(request: Request): boolean {
  const origin = process.env.NEXUS_APP_ORIGIN;
  return Boolean(origin && request.headers.get("origin") === origin);
}

export function authJson(body: object, status = 200) {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

export async function authFetch(
  endpoint: "login" | "me" | "logout",
  options: RequestInit = {}
) {
  const baseUrl = process.env.NEXUS_API_BASE_URL;
  if (!baseUrl) throw new Error("Backend URL is not configured");
  return fetch(`${baseUrl.replace(/\/+$/, "")}/api/v1/auth/${endpoint}`, {
    ...options,
    cache: "no-store",
    signal: AbortSignal.timeout(10000),
  });
}
