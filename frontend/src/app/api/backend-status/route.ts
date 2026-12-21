export async function GET() {
  try {
    const base = process.env.NEXUS_API_BASE_URL;
    if (!base) throw new Error("Backend URL not configured");

    const response = await fetch(`${base.replace(/\/+$/, "")}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    // A responding health endpoint proves reachability only.
    return Response.json({ connected: response.ok }, {
      status: response.ok ? 200 : 503,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return Response.json({ connected: false }, {
      status: 503,
      headers: { "Cache-Control": "no-store" },
    });
  }
}
