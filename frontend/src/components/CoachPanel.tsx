"use client";

import { useEffect, useRef, useState } from "react";
import {
  LANGUAGE_LABEL_MAP,
  requestCoachNudge,
  streamTtsAudio,
  type CoachResponse,
  type LanguageCode,
  type MasteryEvaluateResult,
} from "@/lib/api";

interface CoachPanelProps {
  bookId: number;
  chapterId: number;
  masteryResult: MasteryEvaluateResult;
  transcript: string;
  language: string;
}

function getReadyPrompt(result: MasteryEvaluateResult): string {
  const hasMisconception =
    result.factual_misconception.top_option.toLowerCase() === "yes";
  const missedCausalLink =
    result.missed_key_causal_link.top_option.toLowerCase() === "yes";

  if (hasMisconception) {
    return "Your check-in flagged a small factual mix-up. Ready for a gentle 2-sentence nudge to untangle it?";
  }
  if (missedCausalLink) {
    return "You captured the gist, with one causal link left to connect. Ask the voice coach for a quick hint.";
  }
  if (result.routed_action === "advance_chapter") {
    return "Strong recall! Want a quick bilingual wrap-up nudge before turning to the next chapter?";
  }
  if (result.routed_action === "bilingual_analogy") {
    return "A familiar everyday analogy can make this click faster. Ask the voice coach for a bilingual bridge.";
  }
  return "Ready for a warm, Socratic 2-sentence hint tailored to your last recall summary?";
}

export default function CoachPanel({
  bookId,
  chapterId,
  masteryResult,
  transcript,
  language,
}: CoachPanelProps) {
  const [nudge, setNudge] = useState<CoachResponse | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [loadingNudge, setLoadingNudge] = useState(false);
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  useEffect(() => {
    setNudge(null);
    setError(null);
    replaceAudioUrl(null);
  }, [bookId, chapterId, masteryResult.session_id]);

  const factualMisconception =
    masteryResult.factual_misconception.top_option.toLowerCase() === "yes";
  const missedCausalLink =
    masteryResult.missed_key_causal_link.top_option.toLowerCase() === "yes";
  const primaryExcerpt = masteryResult.retrieved_chunks[0]?.excerpt ?? "";
  const languageLabel =
    LANGUAGE_LABEL_MAP[language as LanguageCode] ?? language;

  async function handleAskCoach() {
    setLoadingNudge(true);
    setLoadingAudio(false);
    setError(null);
    replaceAudioUrl(null);

    try {
      const response = await requestCoachNudge(bookId, chapterId, {
        routed_action: masteryResult.routed_action,
        transcript,
        excerpt: primaryExcerpt,
        factual_misconception: factualMisconception,
        missed_causal_link: missedCausalLink,
      });
      setNudge(response);
      setLoadingNudge(false);

      if (response.nudge_text.trim()) {
        setLoadingAudio(true);
        try {
          const url = await streamTtsAudio(
            response.nudge_text,
            response.language || language,
            0.9,
            response.sample_rate || 24000
          );
          replaceAudioUrl(url);
        } catch (audioErr: unknown) {
          setError(
            audioErr instanceof Error
              ? `Voice playback unavailable: ${audioErr.message}`
              : "Voice playback failed."
          );
        } finally {
          setLoadingAudio(false);
        }
      }
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to reach voice coach."
      );
      setLoadingNudge(false);
      setLoadingAudio(false);
    }
  }

  return (
    <section className="overflow-hidden rounded-2xl border border-warm bg-card shadow-tactile">
      <div className="h-1.5 w-full bg-terracotta" />
      <div className="space-y-4 p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <p className="font-mono text-[10px] uppercase tracking-wider text-terracotta">
              Feature 5 · Streaming Socratic Voice Coach
            </p>
            <h2 className="font-serif text-2xl font-semibold text-ink">
              Native-Script Voice Nudge
            </h2>
            <p className="max-w-xl text-sm text-muted-ink">
              {getReadyPrompt(masteryResult)}
            </p>
          </div>

          <button
            type="button"
            onClick={handleAskCoach}
            disabled={loadingNudge || loadingAudio}
            className="inline-flex shrink-0 items-center gap-2 rounded-full bg-terracotta px-5 py-2.5 text-xs font-semibold text-white shadow-tactile transition-all hover:bg-ink active:scale-95 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loadingNudge
              ? "Drafting Nudge..."
              : loadingAudio
                ? "Streaming Voice..."
                : "Ask Voice Coach →"}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full border border-warm bg-paper px-3 py-1 font-mono text-[11px] text-muted-ink">
            Action:{" "}
            <span className="font-semibold text-ink">
              {masteryResult.routed_action}
            </span>
          </span>
          <span className="rounded-full border border-forest/20 bg-forest-tint px-3 py-1 font-mono text-[11px] text-forest">
            {languageLabel}
          </span>
          {factualMisconception && (
            <span className="rounded-full bg-blush px-3 py-1 font-mono text-[11px] font-medium text-ink">
              Factual check-in flagged
            </span>
          )}
          {missedCausalLink && (
            <span className="rounded-full bg-terracotta-tint px-3 py-1 font-mono text-[11px] font-medium text-terracotta">
              Causal link gap flagged
            </span>
          )}
        </div>

        {nudge && (
          <div className="space-y-3 rounded-xl border border-warm bg-paper/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-forest">
                Coach Reply
              </span>
              <span className="rounded-full border border-warm bg-card px-2.5 py-0.5 font-mono text-[10px] text-muted-ink">
                {nudge.language} · {nudge.sample_rate} Hz
              </span>
            </div>

            <p className="font-serif text-lg leading-relaxed text-ink">
              {nudge.nudge_text}
            </p>

            {loadingAudio && (
              <p className="font-mono text-[11px] text-muted-ink">
                Streaming natural voice audio...
              </p>
            )}

            {audioUrl && (
              <audio
                controls
                autoPlay
                src={audioUrl}
                className="w-full pt-1"
              />
            )}
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-terracotta/40 bg-terracotta-tint px-3.5 py-2.5 font-mono text-xs text-terracotta">
            {error}
          </div>
        )}
      </div>
    </section>
  );
}
