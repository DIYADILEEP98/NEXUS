import type { NextRequest } from "next/server";
import {
  AUTH_COOKIE, authFetch, authJson, cookieOptions, validOrigin,
} from "@/lib/server-auth";

export async function POST(request: NextRequest) {
  if (!validOrigin(request)) {
    return authJson({ message: "Unauthorized request." }, 403);
  }
  const token = request.cookies.get(AUTH_COOKIE)?.value;
  let revoked = false;
  if (token) {
    try {
      const response = await authFetch("logout", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok && response.status !== 401) {
        return authJson({ message: "Logout unavailable. Please retry." }, 503);
      }
      revoked = response.ok;
    } catch {
      return authJson({ message: "Backend unavailable. Please retry." }, 503);
    }
  }
  const result = authJson({ loggedOut: true, backendRevocationConfirmed: revoked });
  result.cookies.set(AUTH_COOKIE, "", { ...cookieOptions(), maxAge: 0 });
  return result;
}
