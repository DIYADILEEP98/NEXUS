"use server";

import { cookies } from "next/headers";
import { AUTH_COOKIE } from "@/lib/server-auth";

export async function fetchForecast() {
  const token = (await cookies()).get(AUTH_COOKIE)?.value;

  const base = process.env.NEXUS_API_BASE_URL?.replace(/\/+$/, "");

  if (!token) {
    return { error: "Please sign in again." };
  }

  if (!base) {
    return { error: "Backend URL is missing." };
  }

  try {
    const response = await fetch(
      `${base}/api/v1/finance/forecast`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(20000),
      }
    );

    if (response.status === 403) {
      return {
        error: "Financial analysis permission required.",
      };
    }

    if (!response.ok) {
      return {
        error: `Forecast unavailable (${response.status}).`,
      };
    }

    return {
      data: await response.json(),
    };
  } catch {
    return {
      error: "Unable to connect to forecasting service.",
    };
  }
}
