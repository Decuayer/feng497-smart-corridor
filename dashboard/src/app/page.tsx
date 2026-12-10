"use client";

import { Dashboard } from "@/components/Dashboard";
import { LoginForm } from "@/components/LoginForm";
import { useSession } from "@/lib/auth";

export default function Home() {
  const session = useSession();
  if (session === undefined)
    return (
      <main className="login-wrap">
        <p className="sub">Loading...</p>
      </main>
    );
  return session ? <Dashboard /> : <LoginForm />;
}
