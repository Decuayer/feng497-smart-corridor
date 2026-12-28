"use client";

import { useState, type FormEvent } from "react";
import { getNotice, login } from "@/lib/auth";

export function LoginForm() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice] = useState(getNotice); // e.g. "Your session expired"

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError("Enter your username and password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
      setPassword("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="login-wrap">
      <form className="login-card" onSubmit={submit} noValidate>
        <h1>Traffic Control Center</h1>
        <p className="sub">Sign in to the operator console.</p>
        {notice && !error && <div className="notice">{notice}</div>}

        <label className="field">
          Username
          <input
            type="text"
            autoComplete="username"
            autoFocus
            value={username}
            onChange={(e) => {
              setUsername(e.target.value);
              setError(null);
            }}
            aria-describedby={error ? "login-error" : undefined}
            aria-invalid={!!error}
          />
        </label>
        <label className="field">
          Password
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              setError(null);
            }}
            aria-describedby={error ? "login-error" : undefined}
            aria-invalid={!!error}
          />
        </label>

        <div id="login-error" role="alert" className="error">
          {error}
        </div>
        <button className="btn btn-wide" type="submit" disabled={busy}>
          {busy ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </main>
  );
}
