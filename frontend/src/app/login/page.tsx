"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import {
  isSupabaseAuthConfigured,
  signInWithEmail,
} from "@/lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const authReady = isSupabaseAuthConfigured();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await signInWithEmail(email.trim(), password);
      router.push("/");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to sign in.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-paper px-6 py-12 text-ink">
      <div className="w-full max-w-md rounded-3xl border border-warm bg-card p-8 shadow-tactile">
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-terracotta">
          VachanLoop · Free Beta
        </p>
        <h1 className="mt-2 font-serif text-3xl font-bold text-ink">
          Welcome back, reader
        </h1>
        <p className="mt-1 text-sm text-muted-ink">
          Sign in to pick up your bilingual reading shelf.
        </p>

        {!authReady && (
          <p className="mt-4 rounded-xl border border-forest/20 bg-forest-tint p-3 font-mono text-xs text-forest">
            Supabase Auth env vars are not set yet in this local environment.
          </p>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label
              htmlFor="login-email"
              className="block font-mono text-[11px] uppercase tracking-wider text-muted-ink"
            >
              Email
            </label>
            <input
              id="login-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="mt-1.5 w-full rounded-xl border border-warm bg-paper/60 px-3.5 py-2.5 text-sm outline-none focus:border-terracotta"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block font-mono text-[11px] uppercase tracking-wider text-muted-ink"
            >
              Password
            </label>
            <input
              id="login-password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1.5 w-full rounded-xl border border-warm bg-paper/60 px-3.5 py-2.5 text-sm outline-none focus:border-terracotta"
            />
          </div>

          {error && (
            <p className="rounded-xl border border-terracotta/40 bg-terracotta-tint p-3 font-mono text-xs text-terracotta">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-white transition-all hover:bg-forest disabled:opacity-60"
          >
            {loading ? "Signing in..." : "Sign In →"}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-muted-ink">
          New here?{" "}
          <Link
            href="/signup"
            className="font-semibold text-terracotta hover:underline"
          >
            Create a free account
          </Link>
        </p>
      </div>
    </main>
  );
}
