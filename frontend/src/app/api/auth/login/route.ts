import {
  AUTH_COOKIE, authFetch, authJson, cookieOptions, validOrigin,
} from "@/lib/server-auth";

export async function POST(request: Request) {
  if (!validOrigin(request)) {
    return authJson({ message: "Unauthorized request." }, 403);
  }
  const body = await request.json().catch(() => null);
  if (!body || typeof body.email !== "string" ||
      typeof body.password !== "string" || !body.email.trim() ||
      !body.password || body.email.length > 254 || body.password.length > 128) {
    return authJson({ message: "Invalid login details." }, 400);
  }
  try {
    const response = await authFetch("login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: body.email.trim(), password: body.password }),
    });
    if (response.status === 401 || response.status === 422) {
      return authJson({ message: "Invalid credentials or account unavailable." }, 401);
    }
    if (!response.ok) {
      return authJson({ message: "Authentication service unavailable." }, 503);
    }
    const tokens = await response.json();
    if (!tokens || typeof tokens.access_token !== "string" ||
        !tokens.access_token || typeof tokens.expires_in !== "number" ||
        !Number.isSafeInteger(tokens.expires_in) || tokens.expires_in <= 0 ||
        tokens.token_type !== "bearer") {
      return authJson({ message: "Invalid authentication response." }, 502);
    }
    const result = authJson({ authenticated: true });
    result.cookies.set(AUTH_COOKIE, tokens.access_token, {
      ...cookieOptions(),
      maxAge: tokens.expires_in,
    });
    return result;
  } catch {
    return authJson({ message: "Unable to connect to NEXUS backend." }, 503);
  }
}
