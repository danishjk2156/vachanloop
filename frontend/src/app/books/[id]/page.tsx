"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import CoachPanel from "@/components/CoachPanel";
import GlossaryPanel from "@/components/GlossaryPanel";
import MasteryCard from "@/components/MasteryCard";
import RecallStudio from "@/components/RecallStudio";
import { TelemetryDrawer } from "@/components/TelemetryDrawer";
import { exportBookNotesToMarkdown } from "@/lib/exportMarkdown";
import { compressPageImage } from "@/lib/imageCompression";
import {
  LANGUAGE_LABEL_MAP,
  checkPhotoLegibility,
  fetchBookById,
  fetchBookSessions,
  fetchChapters,
  uploadChapter,
  type Book,
  type Chapter,
  type ChapterUploadResult,
  type LegibilityCheckResponse,
  type MasteryEvaluateResult,
  type ReadingSession,
  type RecallTranscribeResult,
} from "@/lib/api";

type WorkspaceTab = "recall" | "mastery" | "bridges" | "notes";

const SHOW_DEV_TELEMETRY =
  process.env.NEXT_PUBLIC_ENABLE_DEV_TELEMETRY === "true";

export default function BookWorkspacePage() {
  const params = useParams<{ id: string }>();
  const bookId = Number(params?.id);

  const [book, setBook] = useState<Book | null>(null);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [selectedChapterId, setSelectedChapterId] = useState<number | null>(
    null
  );
  const [sessions, setSessions] = useState<ReadingSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<WorkspaceTab>("recall");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);

  const [chapterLabel, setChapterLabel] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<ChapterUploadResult | null>(
    null
  );
  const [checkingLegibility, setCheckingLegibility] = useState(false);
  const [legibilityResult, setLegibilityResult] =
    useState<LegibilityCheckResponse | null>(null);
  const [legibilityError, setLegibilityError] = useState<string | null>(null);

  const [lastTranscript, setLastTranscript] = useState("");
  const [lastEvaluation, setLastEvaluation] =
    useState<MasteryEvaluateResult | null>(null);

  useEffect(() => {
    if (!Number.isFinite(bookId)) {
      setLoadError("Invalid book ID.");
      setLoading(false);
      return;
    }

    let active = true;
    Promise.all([
      fetchBookById(bookId),
      fetchChapters(bookId),
      fetchBookSessions(bookId),
    ])
      .then(([bookData, chapterData, sessionData]) => {
        if (active) {
          setBook(bookData);
          setChapters(chapterData);
          setSessions(sessionData);
          if (chapterData.length > 0) {
            setSelectedChapterId((prev) =>
              prev && chapterData.some((c) => c.id === prev)
                ? prev
                : chapterData[0].id
            );
          } else {
            setUploadModalOpen(true);
          }
          setLoadError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setLoadError(
            err instanceof Error ? err.message : "Failed to load book workspace"
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [bookId]);

  const activeChapter =
    chapters.find((c) => c.id === selectedChapterId) ?? chapters[0] ?? null;

  function handleSelectChapter(chapterId: number) {
    setSelectedChapterId(chapterId);
    setLastEvaluation(null);
    setLastTranscript("");
  }

  function closeUploadModal() {
    setUploadModalOpen(false);
    setLegibilityResult(null);
    setLegibilityError(null);
    setCheckingLegibility(false);
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const fileList = event.target.files ? Array.from(event.target.files) : [];
    setSelectedFiles(fileList);
    setUploadError(null);
    setLegibilityResult(null);
    setLegibilityError(null);
  }

  async function handleCheckLegibility() {
    const imageFiles = selectedFiles.filter((file) =>
      file.type.startsWith("image/")
    );
    if (imageFiles.length === 0) return;

    setCheckingLegibility(true);
    setLegibilityError(null);
    setLegibilityResult(null);
    try {
      const response = await checkPhotoLegibility(bookId, imageFiles);
      setLegibilityResult(response);
    } catch (err: unknown) {
      setLegibilityError(
        err instanceof Error ? err.message : "Failed to check photo clarity"
      );
    } finally {
      setCheckingLegibility(false);
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const label = chapterLabel.trim();
    if (!label) {
      setUploadError("Please enter a chapter label.");
      return;
    }
    if (selectedFiles.length === 0) {
      setUploadError("Choose a chapter PDF or 1–3 photos of book pages.");
      return;
    }

    setUploading(true);
    setUploadError(null);
    setLastResult(null);
    setUploadStatus("Compressing images & checking SHA-256 cache...");

    try {
      const preparedFiles = await Promise.all(
        selectedFiles.map((f) => compressPageImage(f))
      );
      const result = await uploadChapter(bookId, label, preparedFiles);
      setLastResult(result);
      setUploadStatus(
        result.cache_hit
          ? "Completed from cache · ₹0 spent"
          : "Completed · Markdown chunked & embedded"
      );
      setChapters((prev) => {
        const exists = prev.some((c) => c.id === result.id);
        return exists ? prev : [...prev, result];
      });
      setSelectedChapterId(result.id);
      setLastEvaluation(null);
      setLastTranscript("");
      setChapterLabel("");
      setSelectedFiles([]);
      closeUploadModal();
      setActiveTab("recall");
    } catch (err: unknown) {
      setUploadStatus(null);
      setUploadError(
        err instanceof Error ? err.message : "Failed to scan chapter"
      );
    } finally {
      setUploading(false);
    }
  }

  function handleTranscribed(result: RecallTranscribeResult) {
    setLastTranscript(result.transcript);
  }

  function handleEvaluated(result: MasteryEvaluateResult, transcript: string) {
    setLastEvaluation(result);
    setLastTranscript(transcript);
    setActiveTab("mastery");

    setBook((prev) =>
      prev
        ? {
            ...prev,
            mastery_pct: result.updated_mastery_pct,
            rolling_summary: result.updated_rolling_summary,
          }
        : prev
    );

    const newSession: ReadingSession = {
      id: result.session_id,
      book_id: result.book_id,
      chapter_id: result.chapter_id,
      transcript,
      matched_keyterms: [],
      routed_action: result.routed_action,
      top_probability: result.top_probability,
      comprehension_score: null,
      factual_misconception_prob:
        result.factual_misconception.probabilities.true ??
        result.factual_misconception.probabilities.yes ??
        null,
      missed_causal_link_prob:
        result.missed_key_causal_link.probabilities.true ??
        result.missed_key_causal_link.probabilities.yes ??
        null,
      created_at: new Date().toISOString(),
    };
    setSessions((prev) => [newSession, ...prev]);
  }

  const languageLabel = book
    ? LANGUAGE_LABEL_MAP[book.preferred_language] ?? book.preferred_language
    : "";

  const masteryPct = book
    ? Math.min(100, Math.max(0, book.mastery_pct))
    : 0;

  return (
    <div className="min-h-screen bg-paper text-ink">
      {/* Minimal Sticky App Header (64px) */}
      <header className="sticky top-0 z-30 border-b border-warm bg-paper/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <Link
              href="/library"
              className="shrink-0 rounded-full border border-warm bg-card px-3 py-1.5 font-mono text-xs text-muted-ink transition-colors hover:border-terracotta hover:text-terracotta"
            >
              ← Library
            </Link>
            <div className="min-w-0">
              <div className="flex items-baseline gap-2.5">
                <h1 className="truncate font-serif text-xl font-bold text-ink sm:text-2xl">
                  {book ? book.title : `Book #${params?.id ?? ""}`}
                </h1>
                {book?.author && (
                  <span className="hidden truncate text-xs text-muted-ink md:inline">
                    {book.author}
                  </span>
                )}
              </div>
            </div>
            {book && (
              <span className="hidden shrink-0 rounded-full bg-terracotta-tint px-3 py-1 font-mono text-[11px] font-medium text-terracotta sm:inline-flex">
                {languageLabel}
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-2.5">
            {book && (
              <span className="hidden items-center gap-1.5 rounded-full border border-forest/20 bg-forest-tint px-3 py-1.5 font-mono text-[11px] font-semibold text-forest sm:inline-flex">
                <span className="h-1.5 w-1.5 rounded-full bg-forest" />
                {masteryPct.toFixed(0)}% Mastery
              </span>
            )}
            {book && (
              <button
                type="button"
                onClick={() =>
                  exportBookNotesToMarkdown(book, chapters, sessions)
                }
                className="hidden rounded-full border border-warm bg-card px-3.5 py-1.5 font-mono text-xs text-ink transition-colors hover:bg-sage-tint sm:inline-flex"
              >
                Export .md
              </button>
            )}
            {SHOW_DEV_TELEMETRY && (
              <button
                type="button"
                onClick={() => setDrawerOpen(true)}
                className="rounded-full border border-warm bg-card px-3.5 py-1.5 font-mono text-xs text-ink transition-colors hover:bg-terracotta-tint"
              >
                Stats
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setUploadError(null);
                setUploadModalOpen(true);
              }}
              className="rounded-full bg-ink px-4 py-1.5 text-xs font-semibold text-white shadow-tactile transition-all hover:bg-forest active:scale-95"
            >
              + Scan Pages
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-5 py-7 sm:px-6">
        {loading ? (
          <p className="font-mono text-xs text-muted-ink">
            Loading workspace...
          </p>
        ) : loadError ? (
          <div className="rounded-2xl border border-terracotta/40 bg-terracotta-tint p-6 font-mono text-sm text-terracotta">
            {loadError}
          </div>
        ) : (
          <div className="grid gap-8 lg:grid-cols-[260px_minmax(0,1fr)]">
            {/* Slim Left Chapter Sidebar */}
            <aside className="space-y-6">
              <div>
                <div className="flex items-center justify-between px-1">
                  <h2 className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-ink">
                    Chapters
                  </h2>
                  <span className="font-mono text-[11px] text-muted-ink/70">
                    {chapters.length}
                  </span>
                </div>

                <div className="mt-3 space-y-2">
                  {chapters.map((chapter) => {
                    const isActive = activeChapter?.id === chapter.id;
                    return (
                      <button
                        key={chapter.id}
                        type="button"
                        onClick={() => handleSelectChapter(chapter.id)}
                        className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                          isActive
                            ? "border-terracotta/40 bg-terracotta-tint shadow-sm"
                            : "border-warm bg-card hover:border-ink/25"
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          <span
                            className={`h-2 w-2 shrink-0 rounded-full ${
                              isActive ? "bg-forest" : "bg-warm"
                            }`}
                          />
                          <span className="truncate font-serif text-sm font-semibold text-ink">
                            {chapter.title}
                          </span>
                        </div>
                        <p className="mt-1 pl-4 font-mono text-[10px] text-muted-ink">
                          {chapter.page_count}{" "}
                          {chapter.page_count === 1 ? "page" : "pages"} ·{" "}
                          {chapter.chunk_count} chunks
                        </p>
                      </button>
                    );
                  })}

                  <button
                    type="button"
                    onClick={() => {
                      setUploadError(null);
                      setUploadModalOpen(true);
                    }}
                    className="w-full rounded-xl border border-dashed border-warm bg-paper/60 px-3.5 py-3 text-center font-mono text-xs text-muted-ink transition-colors hover:border-terracotta/50 hover:bg-card hover:text-terracotta"
                  >
                    + Upload PDF or Photos
                  </button>
                </div>
              </div>

              {/* Recent Recall Sessions */}
              <div className="border-t border-warm pt-5">
                <h2 className="px-1 font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-ink">
                  Recent Sessions
                </h2>
                {sessions.length === 0 ? (
                  <p className="mt-2 px-1 text-xs text-muted-ink/80">
                    No recall sessions yet. Record your first summary to save
                    progress here.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {sessions.slice(0, 5).map((session) => (
                      <div
                        key={session.id}
                        className="rounded-xl border border-warm bg-card px-3 py-2.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate font-mono text-[10px] font-semibold text-forest">
                            {session.routed_action || "evaluated"}
                          </span>
                          {session.top_probability !== null && (
                            <span className="font-mono text-[10px] text-terracotta">
                              {Math.round(session.top_probability * 100)}%
                            </span>
                          )}
                        </div>
                        <p className="mt-1 line-clamp-2 text-[11px] text-muted-ink">
                          {session.transcript}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </aside>

            {/* Main Focused Workspace Area */}
            <div className="min-w-0 space-y-6">
              {!activeChapter ? (
                <div className="rounded-3xl border-2 border-dashed border-warm bg-card/70 p-12 text-center">
                  <h2 className="font-serif text-3xl font-semibold text-ink">
                    Scan your first chapter to begin
                  </h2>
                  <p className="mx-auto mt-2 max-w-md text-sm text-muted-ink">
                    Snap 1–3 photos of physical book pages or upload a chapter
                    PDF. VachanLoop caches every upload via SHA-256 so repeat
                    scans cost ₹0.
                  </p>
                  <button
                    type="button"
                    onClick={() => setUploadModalOpen(true)}
                    className="mt-6 rounded-full bg-terracotta px-6 py-2.5 text-sm font-semibold text-white shadow-tactile transition-all hover:bg-ink"
                  >
                    + Scan First Chapter →
                  </button>
                </div>
              ) : (
                <>
                  {/* Segmented Pill Tab Bar */}
                  <nav
                    aria-label="Workspace views"
                    className="inline-flex flex-wrap items-center gap-1 rounded-full border border-warm bg-card p-1.5 shadow-tactile"
                  >
                    {(
                      [
                        { id: "recall", label: "Voice Recall" },
                        {
                          id: "mastery",
                          label: lastEvaluation
                            ? "Mastery Gate ●"
                            : "Mastery Gate",
                        },
                        {
                          id: "bridges",
                          label:
                            activeChapter.idioms.length > 0
                              ? `Micro-Bridges (${activeChapter.idioms.length})`
                              : "Micro-Bridges",
                        },
                        {
                          id: "notes",
                          label: "Chapter Notes",
                        },
                      ] as const
                    ).map((tab) => {
                      const active = activeTab === tab.id;
                      return (
                        <button
                          key={tab.id}
                          type="button"
                          onClick={() => setActiveTab(tab.id)}
                          className={`rounded-full px-4 py-2 text-xs font-semibold transition-all sm:text-sm ${
                            active
                              ? "bg-ink text-white shadow-sm"
                              : "text-muted-ink hover:bg-paper hover:text-ink"
                          }`}
                        >
                          {tab.label}
                        </button>
                      );
                    })}
                  </nav>

                  {/* Focused Tab Content (Progressive Disclosure) */}
                  {activeTab === "recall" && (
                    <RecallStudio
                      bookId={bookId}
                      chapter={activeChapter}
                      onTranscribed={handleTranscribed}
                      onEvaluated={handleEvaluated}
                    />
                  )}

                  {activeTab === "mastery" && (
                    <div className="space-y-6">
                      {lastEvaluation ? (
                        <>
                          <MasteryCard result={lastEvaluation} />
                          <CoachPanel
                            bookId={bookId}
                            chapterId={activeChapter.id}
                            masteryResult={lastEvaluation}
                            transcript={lastTranscript}
                            language={book?.preferred_language ?? "en-IN"}
                          />
                        </>
                      ) : (
                        <div className="rounded-3xl border border-warm bg-card p-10 text-center shadow-tactile">
                          <h3 className="font-serif text-2xl font-semibold text-ink">
                            No mastery check yet for this chapter
                          </h3>
                          <p className="mx-auto mt-2 max-w-md text-sm text-muted-ink">
                            Record a quick spoken recap in Voice Recall first,
                            then run the Glass-Box Mastery Gate to see calibrated
                            probability bars and get a Bulbul voice nudge.
                          </p>
                          <button
                            type="button"
                            onClick={() => setActiveTab("recall")}
                            className="mt-5 rounded-full bg-terracotta px-5 py-2.5 text-sm font-semibold text-white transition-all hover:bg-ink"
                          >
                            Go to Voice Recall →
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {activeTab === "bridges" && (
                    <GlossaryPanel bookId={bookId} chapter={activeChapter} />
                  )}

                  {activeTab === "notes" && (
                    <section className="space-y-6 rounded-3xl border border-warm bg-card p-6 shadow-tactile sm:p-8">
                      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-warm pb-4">
                        <div>
                          <p className="font-mono text-[10px] uppercase tracking-wider text-forest">
                            Indexed Chapter Memory
                          </p>
                          <h2 className="mt-1 font-serif text-2xl font-semibold text-ink">
                            {activeChapter.title}
                          </h2>
                          <p className="mt-1 font-mono text-xs text-muted-ink">
                            {activeChapter.page_count}{" "}
                            {activeChapter.page_count === 1 ? "page" : "pages"}{" "}
                            · {activeChapter.chunk_count} chunks · SHA-256{" "}
                            {activeChapter.source_sha256.slice(0, 12)}
                          </p>
                        </div>
                        <span className="rounded-full bg-forest-tint px-3 py-1 font-mono text-xs font-medium text-forest">
                          {activeChapter.status}
                        </span>
                      </div>

                      <div>
                        <h3 className="font-mono text-[11px] uppercase tracking-wider text-muted-ink">
                          Extracted Keyterms (for Saaras v4 STT)
                        </h3>
                        {activeChapter.keyterms.length > 0 ? (
                          <div className="mt-3 flex flex-wrap gap-2">
                            {activeChapter.keyterms.map((term) => (
                              <span
                                key={term}
                                className="rounded-full border border-sage/30 bg-sage-tint px-3 py-1 font-mono text-xs text-forest"
                              >
                                {term}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <p className="mt-2 text-sm text-muted-ink">
                            No keyterms extracted yet — open Micro-Bridges to
                            backfill automatically.
                          </p>
                        )}
                      </div>

                      <div>
                        <h3 className="font-mono text-[11px] uppercase tracking-wider text-muted-ink">
                          Tricky Idioms (for Mayura Micro-Bridges)
                        </h3>
                        {activeChapter.idioms.length > 0 ? (
                          <div className="mt-3 flex flex-wrap gap-2">
                            {activeChapter.idioms.map((idiom) => (
                              <span
                                key={idiom}
                                className="rounded-full bg-terracotta-tint px-3 py-1 font-mono text-xs text-terracotta"
                              >
                                {idiom}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <p className="mt-2 text-sm text-muted-ink">
                            No idioms extracted yet.
                          </p>
                        )}
                      </div>

                      {book?.rolling_summary && (
                        <div className="rounded-2xl border border-warm bg-paper/70 p-4">
                          <h3 className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                            Book Rolling Summary (Dual Memory)
                          </h3>
                          <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-ink">
                            {book.rolling_summary}
                          </p>
                        </div>
                      )}
                    </section>
                  )}
                </>
              )}
            </div>
          </div>
        )}
      </main>

      {/* Slide-over / Modal: Scan Chapter Pages */}
      {uploadModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-label="Scan Chapter Pages"
        >
          <div className="w-full max-w-md rounded-3xl border border-warm bg-paper p-6 shadow-2xl">
            <div className="flex items-center justify-between border-b border-warm pb-3">
              <div>
                <h2 className="font-serif text-2xl font-semibold text-ink">
                  Scan Chapter Pages
                </h2>
                <p className="font-mono text-[10px] uppercase tracking-wider text-forest">
                  SHA-256 Cached · Repeat uploads ₹0
                </p>
              </div>
              <button
                type="button"
                onClick={closeUploadModal}
                className="rounded-full border border-warm bg-card px-3 py-1 font-mono text-xs transition-colors hover:border-terracotta hover:text-terracotta"
              >
                Close
              </button>
            </div>

            <form onSubmit={handleUpload} className="mt-5 space-y-4">
              <div>
                <label
                  htmlFor="chapter-label"
                  className="block font-mono text-[11px] font-medium uppercase tracking-wider text-muted-ink"
                >
                  Chapter Label
                </label>
                <input
                  id="chapter-label"
                  type="text"
                  required
                  maxLength={200}
                  value={chapterLabel}
                  onChange={(e) => setChapterLabel(e.target.value)}
                  placeholder="e.g., Chapter 2: The Memory Hole"
                  className="mt-1.5 w-full rounded-xl border border-warm bg-card px-3.5 py-2.5 text-sm text-ink outline-none focus:border-terracotta"
                />
              </div>

              <div>
                <label
                  htmlFor="chapter-files"
                  className="block font-mono text-[11px] font-medium uppercase tracking-wider text-muted-ink"
                >
                  PDF or Page Photos (max 3 images)
                </label>
                <input
                  id="chapter-files"
                  type="file"
                  multiple
                  accept="application/pdf,image/jpeg,image/png,image/webp"
                  onChange={handleFileChange}
                  className="mt-1.5 block w-full cursor-pointer rounded-xl border border-dashed border-warm bg-card p-3 text-xs text-muted-ink file:mr-3 file:rounded-full file:border-0 file:bg-ink file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-white hover:file:bg-forest"
                />
                {selectedFiles.length > 0 && (
                  <p className="mt-2 font-mono text-[11px] text-muted-ink">
                    Selected: {selectedFiles.map((f) => f.name).join(", ")}
                  </p>
                )}

                {selectedFiles.some((file) =>
                  file.type.startsWith("image/")
                ) && (
                  <div className="mt-3 space-y-2">
                    <button
                      type="button"
                      onClick={() => void handleCheckLegibility()}
                      disabled={checkingLegibility || uploading}
                      className="inline-flex items-center gap-2 rounded-full border border-forest/30 bg-forest-tint px-3.5 py-1.5 font-mono text-xs font-medium text-forest transition-colors hover:bg-forest hover:text-white disabled:opacity-60"
                    >
                      {checkingLegibility
                        ? "Checking clarity..."
                        : "Check Photo Clarity (Clef)"}
                    </button>

                    {legibilityError && (
                      <div className="rounded-xl border border-terracotta/40 bg-terracotta-tint px-3 py-2 font-mono text-xs text-terracotta">
                        {legibilityError}
                      </div>
                    )}

                    {legibilityResult && (
                      <div className="space-y-2">
                        {legibilityResult.results.map((item) => {
                          const pct = Math.round(
                            item.legible_probability * 100
                          );
                          return item.is_legible ? (
                            <div
                              key={item.filename}
                              className="flex items-center justify-between gap-2 rounded-xl border border-forest/25 bg-forest-tint px-3 py-2"
                            >
                              <span className="truncate font-mono text-[11px] text-ink">
                                {item.filename}
                              </span>
                              <span className="shrink-0 rounded-full bg-card px-2.5 py-0.5 font-mono text-[11px] font-semibold text-forest">
                                Sharp &amp; legible ({pct}%)
                              </span>
                            </div>
                          ) : (
                            <div
                              key={item.filename}
                              className="space-y-1 rounded-xl border border-terracotta/40 bg-terracotta-tint px-3 py-2.5"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="truncate font-mono text-[11px] font-medium text-ink">
                                  {item.filename}
                                </span>
                                <span className="shrink-0 font-mono text-[11px] font-semibold text-terracotta">
                                  Photo looks blurry — retake? ({pct}%)
                                </span>
                              </div>
                              {item.warning && (
                                <p className="font-mono text-[10px] text-terracotta/90">
                                  {item.warning}
                                </p>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {uploadStatus && (
                <div
                  className={`rounded-xl border px-3.5 py-2.5 font-mono text-xs ${
                    lastResult?.cache_hit
                      ? "border-forest/30 bg-forest-tint text-forest"
                      : "border-warm bg-sage-tint text-forest"
                  }`}
                >
                  {uploadStatus}
                </div>
              )}

              {uploadError && (
                <div className="rounded-xl border border-terracotta/40 bg-terracotta-tint px-3.5 py-2.5 font-mono text-xs text-terracotta">
                  {uploadError}
                </div>
              )}

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={closeUploadModal}
                  className="rounded-full border border-warm bg-card px-4 py-2 text-sm text-muted-ink hover:border-ink hover:text-ink"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={uploading}
                  className="rounded-full bg-terracotta px-5 py-2 text-sm font-semibold text-white shadow-tactile transition-all hover:bg-ink disabled:opacity-60"
                >
                  {uploading ? "Scanning..." : "Scan & Index →"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {SHOW_DEV_TELEMETRY && (
        <TelemetryDrawer
          isOpen={drawerOpen}
          onClose={() => setDrawerOpen(false)}
        />
      )}
    </div>
  );
}
