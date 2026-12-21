"use server";

import { cookies } from "next/headers";
import { AUTH_COOKIE } from "@/lib/server-auth";

export async function askFinance(question: string) {

  if (
    typeof question !== "string" ||
    question.trim().length < 5 ||
    question.length > 500
  ) {
    return {
      error: "Enter a question of 5 to 500 characters.",
    };
  }

  const token = (await cookies()).get(AUTH_COOKIE)?.value;

  const base = process.env.NEXUS_API_BASE_URL?.replace(/\/+$/, "");

  if (!token) {
    return { error: "Sign in again." };
  }

  if (!base) {
    return { error: "Backend URL is missing." };
  }

  try {
    const res = await fetch(
      base + "/api/v1/finance/copilot",
      {
        method: "POST",
        headers: {
          Authorization: "Bearer " + token,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          question: question.trim(),
        }),
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(110000),
      }
    );

    if (res.status === 401) {
      return { error: "Session expired. Sign in again." };
    }

    if (res.status === 403) {
      return { error: "Finance and AI permissions required." };
    }

    if (res.status === 422) {
      return {
        error: "Ask about Q1 2027 or change one amount by a percentage, such as 10%.",
      };
    }

    if (!res.ok) {
      return {
        error: "Copilot unavailable. Check Ollama and the forecast API (" + res.status + ").",
      };
    }

    const data = await res.json();

    if (!data?.baseline || !data?.result) {
      return { error: "Incomplete response." };
    }

    return { data };

  } catch {
    return {
      error: "Backend unreachable or timed out. Try again.",
    };
  }
}
