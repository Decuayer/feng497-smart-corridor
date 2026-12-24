"use client";

import { Dashboard } from "@/components/Dashboard";
import { LoginForm } from "@/components/LoginForm";
import { useSession } from "@/lib/auth";
import { useLang } from "@/lib/i18n";
import { setUiLang } from "@/lib/tr/translate";

export default function Home() {
  const session = useSession();
  const [lang] = useLang();
  setUiLang(lang); // before the children render: they look their texts up while rendering
  if (session === undefined)
    return (
      <main className="login-wrap">
        <p className="sub">Loading...</p>
      </main>
    );
  return session ? <Dashboard /> : <LoginForm />;
}
