"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  LANGUAGE_LABEL_MAP,
  requestBookRecap,
  streamTtsAudio,
  type Book,
  type RecapResponse,
} from "@/lib/api";

interface BookCardProps {
  book: Book;
  colorIndex?: number;
}

const SPINE_THEMES = [
  {
    strip: "bg-terracotta",
    pill: "bg-terracotta-tint text-terracotta",
    bar: "bg-terracotta",
  },
  {
    strip: "bg-sage",
    pill: "bg-sage-tint text-forest",
    bar: "bg-sage",
  },
  {
    strip: "bg-blush",
    pill: "bg-paper border border-warm text-muted-ink",
    bar: "bg-forest",
  },
] as const;

export function BookCard({ book, colorIndex }: BookCardProps) {
  const languageLabel =
    LANGUAGE_LABEL_MAP[book.preferred_language] ?? book.preferred_language;
  const clampedMastery = Math.min(100, Math.max(0, book.mastery_pct));
  const theme = SPINE_THEMES[(colorIndex ?? book.id) % SPINE_THEMES.length];
  const hasRecapReady = book.mastery_pct > 0 || Boolean(book.rolling_summary);

  const [recap, setRecap] = useState<RecapResponse | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [loadingRecap, setLoadingRecap] = useState(false);
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [recapError, setRecapError] = useState<string | null>(null);

  // WHY: Track the active object URL in a ref so unmount cleanup always revokes the latest blob URL.
  const audioUrlRef = useRef<string | null>(null);

  function replaceAudioUrl(nextUrl: string | null) {
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
    }
    audioUrlRef.current = nextUrl;
    setAudioUrl(nextUrl);
  }

  useEffect(() => {
    return () => {
      if (audioUrlRef.current) {
        URL.revokeObjectURL(audioUrlRef.current);
        audioUrlRef.current = null;
      }
    };
  }, []);

  async function handlePlayRecap() {
    setLoadingRecap(true);
    setLoadingAudio(false);
    setRecapError(null);
    replaceAudioUrl(null);

    try {
      const response = await requestBookRecap(book.id);
      setRecap(response);
      setLoadingRecap(false);

      if (response.has_content && response.script_text.trim()) {
        setLoadingAudio(true);
        try {
          const url = await streamTtsAudio(
            response.script_text,
            response.language || book.preferred_language,
            0.9,
            response.sample_rate || 24000
          );
          replaceAudioUrl(url);
        } catch (audioErr: unknown) {
          setRecapError(
            audioErr instanceof Error
              ? `Audio failed: ${audioErr.message}`
              : "Failed to stream recap audio."
          );
        } finally {
          setLoadingAudio(false);
        }
      }
    } catch (err: unknown) {
      setRecapError(
        err instanceof Error ? err.message : "Failed to load recap."
      );
      setLoadingRecap(false);
      setLoadingAudio(false);
    }
  }

  return (
    <article className="flex flex-col justify-between overflow-hidden rounded-2xl border border-warm bg-card shadow-tactile transition-all duration-200 hover:shadow-tactile-hover">
      <div>
        {/* Colorful mini book-spine accent strip inspired by Stitch design */}
        <div className={`h-3 w-full ${theme.strip}`} />

        <div className="space-y-4 p-6">
          <div className="flex items-start justify-between gap-3">
            <span
              className={`inline-flex items-center rounded-full px-3 py-1 font-mono text-xs font-medium ${theme.pill}`}
            >
              {languageLabel}
            </span>
            <span
              className="select-none font-mono text-xs text-muted-ink/60"
              aria-hidden="true"
            >
              •••
            </span>
          </div>

          <div>
            <h2 className="font-serif text-2xl font-semibold leading-snug text-ink">
              {book.title}
            </h2>
            {book.author ? (
              <p className="mt-1 text-sm text-muted-ink">{book.author}</p>
            ) : (
              <p className="mt-1 text-sm italic text-muted-ink/60">
                Unknown author
              </p>
            )}
          </div>

          <div className="space-y-2 pt-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-muted-ink">Mastery Progress</span>
              <span className="font-mono font-semibold text-ink">
                {clampedMastery.toFixed(0)}%
              </span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full border border-warm bg-paper">
              <div
                className={`h-full rounded-full transition-all ${theme.bar}`}
                style={{ width: `${clampedMastery}%` }}
              />
            </div>
          </div>
        </div>
      </div>

      <div className="border-t border-warm bg-paper/60 px-6 py-4 space-y-3">
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={handlePlayRecap}
            disabled={loadingRecap || loadingAudio}
            title={
              hasRecapReady
                ? "Play your 45s Previously On audio briefing"
                : "Snap your first pages or click to check recap status"
            }
            className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 font-mono text-xs font-medium transition-all active:scale-95 disabled:cursor-not-allowed disabled:opacity-60 ${
              hasRecapReady
                ? "border-forest/30 bg-forest-tint text-forest hover:bg-forest hover:text-white"
                : "border-warm bg-paper text-muted-ink hover:border-terracotta/40 hover:text-ink"
            }`}
          >
            <span aria-hidden="true">▶</span>
            <span>
              {loadingRecap
                ? "Scripting..."
                : loadingAudio
                  ? "Voicing..."
                  : "45s Recap"}
            </span>
          </button>

          <Link
            href={`/books/${book.id}`}
            className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-semibold text-white transition-all hover:bg-forest active:scale-95"
          >
            <span>Open Book</span>
            <span className="text-terracotta" aria-hidden="true">
              →
            </span>
          </Link>
        </div>

        {(recap || recapError) && (
          <div className="space-y-2 rounded-xl border border-warm bg-card p-3">
            {recap && (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-forest">
                    Previously On...
                  </span>
                  {recap.has_content && (
                    <span className="font-mono text-[10px] text-muted-ink">
                      {recap.language}
                    </span>
                  )}
                </div>
                <p className="text-xs leading-relaxed text-ink">
                  {recap.script_text ||
                    "Snap your first chapter and record a recall summary to unlock your 45s briefing."}
                </p>
                {audioUrl && (
                  <audio
                    controls
                    autoPlay
                    src={audioUrl}
                    className="h-9 w-full pt-1"
                  />
                )}
              </>
            )}

            {recapError && (
              <div
                role="alert"
                className="flex items-start justify-between gap-2 rounded-lg border border-terracotta/30 bg-terracotta-tint px-2.5 py-2"
              >
                <p className="font-mono text-[11px] leading-snug text-terracotta">
                  {recapError}
                </p>
                <button
                  type="button"
                  onClick={() => setRecapError(null)}
                  aria-label="Dismiss recap error"
                  className="shrink-0 rounded px-1 font-mono text-xs text-terracotta/80 transition-colors hover:bg-terracotta/15 hover:text-terracotta"
                >
                  ×
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </article>
  );
}
