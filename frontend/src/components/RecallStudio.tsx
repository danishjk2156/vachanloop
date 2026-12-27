"use client";

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import {
  evaluateMastery,
  transcribeRecall,
  type Chapter,
  type MasteryEvaluateResult,
  type RecallTranscribeResult,
} from "@/lib/api";

interface RecallStudioProps {
  bookId: number;
  chapter: Chapter;
  onTranscribed: (result: RecallTranscribeResult) => void;
  onEvaluated: (result: MasteryEvaluateResult, transcript: string) => void;
}

const MAX_RECORD_SECONDS = 60;
const REST_CUTOFF_SECONDS = 28;

function formatTimer(totalSeconds: number): string {
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export default function RecallStudio({
  bookId,
  chapter,
  onTranscribed,
  onEvaluated,
}: RecallStudioProps) {
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const secondsRef = useRef<number>(0);

  const [isRecording, setIsRecording] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [micError, setMicError] = useState<string | null>(null);

  const [transcribing, setTranscribing] = useState(false);
  const [transcribeError, setTranscribeError] = useState<string | null>(null);
  const [recallResult, setRecallResult] =
    useState<RecallTranscribeResult | null>(null);
  const [transcriptDraft, setTranscriptDraft] = useState("");

  const [evaluating, setEvaluating] = useState(false);
  const [evaluateError, setEvaluateError] = useState<string | null>(null);

  useEffect(() => {
    setRecallResult(null);
    setTranscriptDraft("");
    setTranscribeError(null);
    setEvaluateError(null);
    setMicError(null);
  }, [chapter.id]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      }
    };
  }, []);

  function stopTimer() {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }

  function releaseStream() {
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
  }

  async function runTranscription(file: File, durationSeconds?: number) {
    setTranscribing(true);
    setTranscribeError(null);
    setEvaluateError(null);
    try {
      const result = await transcribeRecall(
        bookId,
        chapter.id,
        file,
        durationSeconds
      );
      setRecallResult(result);
      setTranscriptDraft(result.transcript);
      onTranscribed(result);
    } catch (err: unknown) {
      setTranscribeError(
        err instanceof Error ? err.message : "Failed to transcribe audio."
      );
    } finally {
      setTranscribing(false);
    }
  }

  async function startRecording() {
    setMicError(null);
    setTranscribeError(null);
    setEvaluateError(null);

    if (
      typeof window === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setMicError(
        "Microphone recording is unavailable in this browser. Use the audio upload link below."
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;

      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "";

      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);

      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];
      secondsRef.current = 0;
      setElapsedSeconds(0);

      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        const recordedDuration = Math.max(1, secondsRef.current);
        const type = recorder.mimeType || "audio/webm";
        const blob = new Blob(audioChunksRef.current, { type });
        const ext = type.includes("ogg")
          ? "ogg"
          : type.includes("mp4")
            ? "m4a"
            : "webm";
        const file = new File([blob], `recall-${chapter.id}.${ext}`, { type });
        releaseStream();
        void runTranscription(file, recordedDuration);
      };

      recorder.start();
      setIsRecording(true);

      timerRef.current = setInterval(() => {
        secondsRef.current += 1;
        setElapsedSeconds(secondsRef.current);
        if (secondsRef.current >= MAX_RECORD_SECONDS) {
          stopRecording();
        }
      }, 1000);
    } catch (err: unknown) {
      releaseStream();
      setIsRecording(false);
      setMicError(
        err instanceof Error && err.name === "NotAllowedError"
          ? "Microphone permission was denied. Allow mic access or upload an audio file."
          : "Could not start recording. You can upload an audio file below."
      );
    }
  }

  function stopRecording() {
    stopTimer();
    setIsRecording(false);
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    } else {
      releaseStream();
    }
  }

  function handleAudioUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setMicError(null);

    const probe = document.createElement("audio");
    const objectUrl = URL.createObjectURL(file);
    probe.preload = "metadata";
    probe.src = objectUrl;
    probe.onloadedmetadata = () => {
      const duration = Number.isFinite(probe.duration)
        ? Math.max(1, Math.round(probe.duration))
        : undefined;
      URL.revokeObjectURL(objectUrl);
      void runTranscription(file, duration);
    };
    probe.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      void runTranscription(file);
    };
  }

  async function handleEvaluate() {
    const cleaned = transcriptDraft.trim();
    if (!cleaned) {
      setEvaluateError("Record or enter a spoken summary first.");
      return;
    }

    setEvaluating(true);
    setEvaluateError(null);
    try {
      const result = await evaluateMastery(bookId, chapter.id, {
        transcript: cleaned,
        matched_keyterms: recallResult?.matched_keyterms ?? [],
      });
      onEvaluated(result, cleaned);
    } catch (err: unknown) {
      setEvaluateError(
        err instanceof Error ? err.message : "Failed to evaluate mastery."
      );
    } finally {
      setEvaluating(false);
    }
  }

  const routeBadgeLabel = recallResult
    ? recallResult.route_used === "rest"
      ? `≤ ${REST_CUTOFF_SECONDS}s → REST`
      : `> ${REST_CUTOFF_SECONDS}s → Stream`
    : null;

  return (
    <div className="space-y-6">
      {/* Deep Forest Green Hero Voice Studio Card (Stitch Design) */}
      <section className="overflow-hidden rounded-3xl bg-forest p-8 text-white shadow-tactile sm:p-10">
        <div className="mx-auto flex max-w-xl flex-col items-center text-center">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 font-mono text-[11px] text-white/85">
            <span className="h-1.5 w-1.5 rounded-full bg-[#F4A68E]" />
            Saaras v4 · Code-Mixed Voice Recall
          </span>

          <h2 className="mt-4 font-serif text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">
            {chapter.title}
          </h2>
          <p className="mt-2.5 max-w-md text-sm leading-relaxed text-white/75 sm:text-base">
            Close the book. Explain what you just read in your own words — in
            English, your mother tongue, or natural code-mixed speech.
          </p>

          {/* Centered 72px Terracotta Mic Button */}
          <div className="mt-8 flex flex-col items-center gap-4">
            <button
              type="button"
              onClick={isRecording ? stopRecording : startRecording}
              disabled={transcribing}
              aria-label={isRecording ? "Stop recording" : "Start recording"}
              className={`relative flex h-20 w-20 items-center justify-center rounded-full shadow-lg transition-all duration-200 active:scale-95 disabled:opacity-60 ${
                isRecording
                  ? "bg-white text-terracotta ring-8 ring-terracotta/40"
                  : "bg-terracotta text-white ring-8 ring-white/10 hover:scale-105 hover:ring-terracotta/30"
              }`}
            >
              {isRecording ? (
                <span className="h-6 w-6 rounded-sm bg-terracotta" />
              ) : (
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  viewBox="0 0 24 24"
                  fill="currentColor"
                  className="h-8 w-8"
                  aria-hidden="true"
                >
                  <path d="M8.25 4.5a3.75 3.75 0 1 1 7.5 0v8.25a3.75 3.75 0 1 1-7.5 0V4.5Z" />
                  <path d="M6 10.5a.75.75 0 0 1 .75.75v1.5a5.25 5.25 0 1 0 10.5 0v-1.5a.75.75 0 0 1 1.5 0v1.5a6.751 6.751 0 0 1-6 6.709v2.291h3a.75.75 0 0 1 0 1.5h-7.5a.75.75 0 0 1 0-1.5h3v-2.291a6.751 6.751 0 0 1-6-6.709v-1.5A.75.75 0 0 1 6 10.5Z" />
                </svg>
              )}
            </button>

            <div className="space-y-1">
              <p className="font-mono text-sm tracking-wider text-white">
                {isRecording
                  ? `Recording · ${formatTimer(elapsedSeconds)} / 01:00`
                  : transcribing
                    ? "Transcribing with Saaras v4..."
                    : "Tap to speak (15–60s)"}
              </p>

              <label className="inline-block cursor-pointer text-xs text-white/65 underline decoration-white/30 underline-offset-4 transition-colors hover:text-white">
                or upload an audio file
                <input
                  type="file"
                  accept="audio/*,video/webm"
                  onChange={handleAudioUpload}
                  disabled={isRecording || transcribing}
                  className="sr-only"
                />
              </label>
            </div>
          </div>

          {micError && (
            <p className="mt-4 rounded-xl border border-[#F4A68E]/40 bg-white/10 px-4 py-2 font-mono text-xs text-[#F4D5CE]">
              {micError}
            </p>
          )}
          {transcribeError && (
            <p className="mt-4 rounded-xl border border-[#F4A68E]/40 bg-white/10 px-4 py-2 font-mono text-xs text-[#F4D5CE]">
              {transcribeError}
            </p>
          )}
        </div>
      </section>

      {/* Clean Transcript & Evaluate Card */}
      <section className="rounded-2xl border border-warm bg-card p-6 shadow-tactile">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-serif text-xl font-semibold text-ink">
              Your Spoken Transcript
            </h3>
            <p className="text-xs text-muted-ink">
              Edit if needed, then run the Glass-Box Mastery Gate.
            </p>
          </div>
          {routeBadgeLabel && (
            <span className="rounded-full border border-forest/25 bg-forest-tint px-3 py-1 font-mono text-[11px] font-medium text-forest">
              {routeBadgeLabel}
              {recallResult?.duration_seconds
                ? ` · ${recallResult.duration_seconds.toFixed(0)}s`
                : ""}
            </span>
          )}
        </div>

        <textarea
          value={transcriptDraft}
          onChange={(e) => setTranscriptDraft(e.target.value)}
          rows={4}
          placeholder="Your code-mixed transcript will appear here after you speak (or type a quick summary to test Mastery Gate directly)..."
          className="mt-4 w-full rounded-xl border border-warm bg-paper/70 px-4 py-3 text-sm leading-relaxed text-ink outline-none transition-colors focus:border-terracotta"
        />

        {recallResult && recallResult.matched_keyterms.length > 0 && (
          <div className="mt-4">
            <p className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
              Matched Book Keyterms
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {recallResult.matched_keyterms.map((term) => (
                <span
                  key={term}
                  className="rounded-full border border-sage/30 bg-sage-tint px-3 py-1 font-mono text-xs font-medium text-forest"
                >
                  ✓ {term}
                </span>
              ))}
            </div>
          </div>
        )}

        {evaluateError && (
          <div className="mt-4 rounded-xl border border-terracotta/40 bg-terracotta-tint px-3.5 py-2.5 font-mono text-xs text-terracotta">
            {evaluateError}
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-warm pt-4">
          <span className="font-mono text-[11px] text-muted-ink">
            Grounded against {chapter.chunk_count} chapter chunks via
            EmbeddingGemma 2
          </span>
          <button
            type="button"
            onClick={handleEvaluate}
            disabled={evaluating || !transcriptDraft.trim()}
            className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-white shadow-tactile transition-all hover:bg-forest active:scale-95 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <span>
              {evaluating ? "Evaluating with Prism..." : "Check My Understanding"}
            </span>
            <span className="text-terracotta" aria-hidden="true">
              →
            </span>
          </button>
        </div>
      </section>
    </div>
  );
}
