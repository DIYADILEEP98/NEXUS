"use server";

import { cookies } from "next/headers";

import { AUTH_COOKIE } from "@/lib/server-auth";

type Facts = {
  vendor: string;
  amount: string;
  date: string;
  count: number;
  median: string | null;
  maximum: string | null;
  multiple: string | null;
};

export async function evidence(
  id: string
): Promise<Facts | { error: string }> {

  const token = (await cookies()).get(AUTH_COOKIE)?.value;

  const base = process.env.NEXUS_API_BASE_URL?.replace(
    /\/+$/,
    ""
  );

  if (
    !token ||
    !base ||
    typeof id !== "string" ||
    !/^T\d{6}$/.test(id)
  ) {
    return {
      error: "Check your session and transaction ID.",
    };
  }

  const response = await fetch(
    base + "/api/v1/finance/evidence/" + id,
    {
      headers: {
        Authorization: "Bearer " + token,
      },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(20000),
    }
  );

  if (!response.ok) {
    return {
      error:
        "Evidence unavailable. HTTP " + response.status,
    };
  }

  return await response.json();
}
