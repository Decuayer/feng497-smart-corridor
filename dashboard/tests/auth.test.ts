import { afterEach, describe, expect, it, vi } from "vitest";
import { getSession, hasRole, login, logout } from "../src/lib/auth";

const ok = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });

async function signIn(role: string) {
  const call = vi.fn(async (..._args: unknown[]) =>
    ok({ access_token: "t0k", username: "u", role, expires_in: 60 }),
  );
  vi.stubGlobal("fetch", call);
  await login("u", "p");
  return call;
}

describe("auth", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("uses the versioned API and ranks the roles", async () => {
    const call = await signIn("operator");
    expect(call.mock.calls[0][0]).toBe("http://localhost:8000/api/v1/auth/login");
    expect([hasRole("viewer"), hasRole("operator"), hasRole("admin")]).toEqual([true, true, false]);
  });

  it("revokes the token on sign-out", async () => {
    const call = await signIn("viewer");
    logout();
    expect(getSession()).toBeNull();
    const [url, init] = call.mock.calls[1] as [string, RequestInit];
    expect(url).toContain("/api/v1/auth/logout");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer t0k");
  });
});
