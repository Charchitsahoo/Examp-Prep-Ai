"use client";

import { GraduationCap } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Card, ErrorBanner, buttonClass, inputClass } from "@/components/ui";
import { api } from "@/lib/api";

export default function LoginPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(undefined);
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    try {
      await api(`/auth/${mode}`, "POST", fields);
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/");
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <div className="mb-5 flex items-center gap-2 text-lg font-semibold">
          <GraduationCap className="h-6 w-6 text-indigo-600" aria-hidden /> ExamPrep AI
        </div>
        <ErrorBanner message={error} />
        <form onSubmit={submit} className="grid gap-3">
          {mode === "register" && (
            <input name="name" className={inputClass} placeholder="Your name" aria-label="Name" required maxLength={100} />
          )}
          <input name="email" type="email" className={inputClass} placeholder="Email" aria-label="Email" required />
          <input
            name="password"
            type="password"
            className={inputClass}
            placeholder="Password (8+ characters)"
            aria-label="Password"
            required
            minLength={8}
            maxLength={128}
          />
          <button className={buttonClass} disabled={busy}>
            {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>
        <button
          className="mt-4 w-full text-sm text-indigo-700 hover:underline"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError(undefined);
          }}
        >
          {mode === "login" ? "New here? Create an account" : "Already have an account? Sign in"}
        </button>
      </Card>
    </main>
  );
}
