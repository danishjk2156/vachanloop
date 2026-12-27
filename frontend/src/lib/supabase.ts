/**
 * Lightweight Supabase Auth REST helper (zero extra SDK bundle weight).
 * Works gracefully in local dev when NEXT_PUBLIC_SUPABASE_URL is unset.
 */

export interface AuthSession {
  access_token: string;
  user: {
    id: string;
    email?: string;
  };
}

const SESSION_KEY = "vachanloop_supabase_session";

const SUPABASE_URL =
  process.env.NEXT_PUBLIC_SUPABASE_URL?.replace(/\/+$/, "") || "";
const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "";

export function isSupabaseAuthConfigured(): boolean {
  return Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);
}

export function getStoredSession(): AuthSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthSession;
    return parsed?.access_token ? parsed : null;
  } catch {
    return null;
  }
}

export function getAccessToken(): string | null {
  return getStoredSession()?.access_token ?? null;
}

function saveSession(session: AuthSession): void {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  }
}

export function signOut(): void {
  if (typeof window !== "undefined") {
    window.localStorage.removeItem(SESSION_KEY);
  }
}

export async function signInWithEmail(
  email: string,
  password: string
): Promise<AuthSession> {
  if (!isSupabaseAuthConfigured()) {
    throw new Error(
      "Supabase Auth is not configured. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY."
    );
  }

  const res = await fetch(
    `${SUPABASE_URL}/auth/v1/token?grant_type=password`,
    {
      method: "POST",
      headers: {
        apikey: SUPABASE_ANON_KEY,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ email, password }),
    }
  );
  const data = (await res.json()) as {
    access_token?: string;
    user?: { id: string; email?: string };
    error_description?: string;
    msg?: string;
  };
  if (!res.ok || !data.access_token || !data.user) {
    throw new Error(data.error_description || data.msg || "Sign-in failed.");
  }
  const session: AuthSession = {
    access_token: data.access_token,
    user: data.user,
  };
  saveSession(session);
  return session;
}

export async function signUpWithEmail(
  email: string,
  password: string
): Promise<{ session: AuthSession | null; needsEmailConfirmation: boolean }> {
  if (!isSupabaseAuthConfigured()) {
    throw new Error(
      "Supabase Auth is not configured. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY."
    );
  }

  const res = await fetch(`${SUPABASE_URL}/auth/v1/signup`, {
    method: "POST",
    headers: {
      apikey: SUPABASE_ANON_KEY,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email, password }),
  });
  const data = (await res.json()) as {
    access_token?: string;
    user?: { id: string; email?: string };
    error_description?: string;
    msg?: string;
  };
  if (!res.ok) {
    throw new Error(data.error_description || data.msg || "Sign-up failed.");
  }
  if (data.access_token && data.user) {
    const session: AuthSession = {
      access_token: data.access_token,
      user: data.user,
    };
    saveSession(session);
    return { session, needsEmailConfirmation: false };
  }
  return { session: null, needsEmailConfirmation: true };
}
