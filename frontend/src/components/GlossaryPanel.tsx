"use client";

import { useEffect, useState } from "react";
import {
  fetchChapterGlossary,
  type Chapter,
  type GlossaryResponse,
} from "@/lib/api";

interface GlossaryPanelProps {
  bookId: number;
  chapter: Chapter;
}

type GlossaryMode = "code-mixed" | "modern-colloquial";

export default function GlossaryPanel({ bookId, chapter }: GlossaryPanelProps) {
  const [mode, setMode] = useState<GlossaryMode>("code-mixed");
  const [glossary, setGlossary] = useState<GlossaryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setGlossary(null);
    setError(null);
  }, [chapter.id]);

  async function handleLoadGlossary() {
    setLoading(true);
    setError(null);
    try {
      const response = await fetchChapterGlossary(bookId, chapter.id, mode);
      setGlossary(response);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load bilingual micro-bridges."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="overflow-hidden rounded-2xl border border-warm bg-card shadow-tactile">
      <div className="h-1.5 w-full bg-sage" />
      <div className="space-y-4 p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <p className="font-mono text-[10px] uppercase tracking-wider text-forest">
              Feature 6 · Mayura Micro-Bridges
            </p>
            <h2 className="font-serif text-2xl font-semibold text-ink">
              Bilingual Idiom Bridges
            </h2>
            <p className="text-sm text-muted-ink">
              Turn tricky English phrases from{" "}
              <span className="font-medium text-ink">{chapter.title}</span> into
              bite-sized native-language equivalents.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Mode toggle pill */}
            <div
              className="inline-flex rounded-full border border-warm bg-paper p-1"
              role="group"
              aria-label="Translation style mode"
            >
              {(["code-mixed", "modern-colloquial"] as const).map((option) => {
                const active = mode === option;
                return (
                  <button
                    key={option}
                    type="button"
                    onClick={() => setMode(option)}
                    className={`rounded-full px-3 py-1 font-mono text-[11px] font-medium transition-colors ${
                      active
                        ? "bg-forest text-white"
                        : "text-muted-ink hover:text-ink"
                    }`}
                  >
                    {option}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={handleLoadGlossary}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-full bg-ink px-4 py-2 text-xs font-semibold text-white transition-all hover:bg-forest active:scale-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? "Bridging..." : "Bilingual Micro-Bridges"}
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-terracotta/40 bg-terracotta-tint px-3.5 py-2.5 font-mono text-xs text-terracotta">
            {error}
          </div>
        )}

        {glossary && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full border border-warm bg-paper px-3 py-1 font-mono text-[11px] text-muted-ink">
                  {glossary.target_language} · {glossary.mode}
                </span>
                {glossary.cache_hit && (
                  <span className="rounded-full border border-forest/30 bg-forest-tint px-3 py-1 font-mono text-[11px] font-semibold text-forest">
                    Cached · ₹0
                  </span>
                )}
              </div>
              <span className="font-mono text-[11px] text-muted-ink">
                {glossary.entries.length}{" "}
                {glossary.entries.length === 1 ? "bridge" : "bridges"}
              </span>
            </div>

            {glossary.entries.length === 0 ? (
              <p className="rounded-xl border border-dashed border-warm bg-paper/50 p-4 text-xs text-muted-ink">
                No tricky idioms were extracted for this chapter yet.
              </p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                {glossary.entries.map((entry, idx) => (
                  <article
                    key={`${entry.phrase}-${idx}`}
                    className="rounded-xl border border-warm bg-paper/60 p-4 transition-colors hover:border-sage"
                  >
                    <p className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                      English Phrase
                    </p>
                    <p className="mt-1 font-serif text-base font-semibold text-ink">
                      {entry.phrase}
                    </p>
                    <div className="mt-2.5 border-t border-warm pt-2.5">
                      <p className="font-mono text-[10px] uppercase tracking-wider text-forest">
                        Bilingual Bridge
                      </p>
                      <p className="mt-1 text-sm leading-relaxed text-ink">
                        {entry.translation}
                      </p>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
