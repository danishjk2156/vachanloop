"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { BookCard } from "@/components/BookCard";
import { ColdStartBanner } from "@/components/ColdStartBanner";
import { TelemetryDrawer } from "@/components/TelemetryDrawer";
import {
  LANGUAGE_LABEL_MAP,
  SUPPORTED_LANGUAGES,
  createBook,
  fetchBooks,
  fetchHealth,
  type Book,
  type HealthResponse,
  type LanguageCode,
} from "@/lib/api";

const SHOW_DEV_TELEMETRY =
  process.env.NEXT_PUBLIC_ENABLE_DEV_TELEMETRY === "true";

const DEFAULT_FILTER_CODES: LanguageCode[] = [
  "ta-IN",
  "hi-IN",
  "te-IN",
  "en-IN",
];

function shortCodeBadge(code: LanguageCode): string {
  const prefix = code.split("-")[0].toUpperCase();
  return code === "en-IN" ? "EN" : `${prefix}+EN`;
}

export default function LibraryPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [wakingUp, setWakingUp] = useState(false);

  const [books, setBooks] = useState<Book[]>([]);
  const [booksLoading, setBooksLoading] = useState(true);
  const [booksError, setBooksError] = useState<string | null>(null);
  const [selectedFilter, setSelectedFilter] = useState<"all" | LanguageCode>(
    "all"
  );

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);

  const [title, setTitle] = useState("");
  const [author, setAuthor] = useState("");
  const [preferredLanguage, setPreferredLanguage] =
    useState<LanguageCode>("ta-IN");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const coldStartTimer = setTimeout(() => {
      if (active) setWakingUp(true);
    }, 2000);

    fetchHealth()
      .then((data) => {
        if (active) {
          setHealth(data);
          setHealthError(null);
          setWakingUp(false);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setHealthError(
            err instanceof Error ? err.message : "Backend unreachable"
          );
          setWakingUp(false);
        }
      })
      .finally(() => {
        clearTimeout(coldStartTimer);
      });

    fetchBooks()
      .then((data) => {
        if (active) {
          setBooks(data);
          setBooksError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setBooksError(
            err instanceof Error ? err.message : "Failed to load books"
          );
        }
      })
      .finally(() => {
        if (active) setBooksLoading(false);
      });

    return () => {
      active = false;
      clearTimeout(coldStartTimer);
    };
  }, []);

  const filterCodes = useMemo(() => {
    const codeSet = new Set<LanguageCode>(DEFAULT_FILTER_CODES);
    for (const book of books) {
      codeSet.add(book.preferred_language);
    }
    return Array.from(codeSet);
  }, [books]);

  const filteredBooks = useMemo(() => {
    if (selectedFilter === "all") return books;
    return books.filter((b) => b.preferred_language === selectedFilter);
  }, [books, selectedFilter]);

  const avgMastery = useMemo(() => {
    if (books.length === 0) return 0;
    return Math.round(
      books.reduce((sum, b) => sum + (b.mastery_pct || 0), 0) / books.length
    );
  }, [books]);

  const stackBooks = books.slice(0, 3);

  function openAddBookModal() {
    setFormError(null);
    setModalOpen(true);
  }

  async function handleAddBook(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleanTitle = title.trim();
    if (!cleanTitle) {
      setFormError("Please enter a book title.");
      return;
    }

    setSubmitting(true);
    setFormError(null);
    try {
      const created = await createBook({
        title: cleanTitle,
        author: author.trim(),
        preferred_language: preferredLanguage,
      });
      setBooks((prev) => [created, ...prev]);
      setTitle("");
      setAuthor("");
      setPreferredLanguage("ta-IN");
      setModalOpen(false);
    } catch (err: unknown) {
      setFormError(
        err instanceof Error ? err.message : "Failed to create book"
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="sticky top-0 z-30 border-b border-warm/70 bg-paper/95 backdrop-blur-sm">
        <div className="mx-auto flex w-full max-w-7xl items-center justify-between gap-4 px-5 py-4 sm:px-6">
          <Link href="/" className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-warm bg-terracotta-tint text-terracotta">
              <span className="font-serif text-xl font-bold">V</span>
            </div>
            <div className="flex flex-col">
              <span className="font-serif text-2xl font-bold leading-none tracking-tight text-ink">
                VachanLoop
              </span>
              <span className="mt-1 text-xs text-muted-ink">My Library</span>
            </div>
          </Link>

          <div className="flex items-center gap-2.5 sm:gap-3">
            <span
              className={`hidden items-center gap-2 rounded-full border border-warm px-3 py-1.5 font-mono text-xs font-medium sm:inline-flex ${
                health
                  ? "bg-forest-tint text-forest"
                  : healthError
                    ? "bg-terracotta-tint text-terracotta"
                    : "bg-card text-muted-ink"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health
                    ? "bg-forest"
                    : healthError
                      ? "bg-terracotta"
                      : "bg-muted-ink/40"
                }`}
              />
              {health
                ? `API: ${health.status}`
                : healthError
                  ? "API offline"
                  : "Checking..."}
            </span>

            {SHOW_DEV_TELEMETRY && (
              <button
                type="button"
                onClick={() => setDrawerOpen(true)}
                className="inline-flex items-center rounded-full border border-warm bg-card px-4 py-2 text-sm font-medium text-ink transition-all hover:bg-terracotta-tint active:scale-95"
              >
                Stats
              </button>
            )}

            <button
              type="button"
              onClick={openAddBookModal}
              className="inline-flex items-center gap-2 rounded-full bg-ink px-4 py-2 text-sm font-medium text-white shadow-tactile transition-all hover:bg-forest active:scale-95 sm:px-5"
            >
              <span>+ Add Book</span>
              <span className="text-terracotta" aria-hidden="true">
                →
              </span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-8 px-5 py-8 sm:px-6">
        <ColdStartBanner visible={wakingUp && !health && !healthError} />

        {/* Forest Hero + Reading Streak / Mastery Summary */}
        <section className="relative overflow-hidden rounded-3xl bg-forest p-7 text-white shadow-tactile lg:p-10">
          <div className="relative z-10 grid grid-cols-1 items-center gap-8 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-7">
              <h1 className="font-serif text-3xl font-bold leading-[1.12] tracking-tight sm:text-5xl">
                Your reading shelf,
                <br />
                <span className="font-semibold italic text-[#F4A68E]">
                  remembered out loud.
                </span>
              </h1>
              <div className="flex flex-wrap gap-3 pt-1">
                <span className="rounded-full border border-white/15 bg-white/10 px-3.5 py-1.5 font-mono text-xs text-white">
                  {books.length} {books.length === 1 ? "book" : "books"} on shelf
                </span>
                <span className="rounded-full border border-white/15 bg-white/10 px-3.5 py-1.5 font-mono text-xs text-white">
                  Avg Mastery: {avgMastery}%
                </span>
                <span className="rounded-full border border-white/15 bg-white/10 px-3.5 py-1.5 font-mono text-xs text-[#F4A68E]">
                  Free Beta Active
                </span>
              </div>
            </div>

            <div className="flex justify-center lg:col-span-5 lg:justify-end">
              <div className="w-full max-w-sm space-y-2.5 rounded-2xl border border-white/15 bg-white/10 p-5 backdrop-blur-sm">
                {stackBooks.length > 0 ? (
                  <>
                    <div className="mx-auto flex h-9 w-4/5 -rotate-1 items-center justify-between rounded-lg bg-blush px-4 text-ink shadow-sm">
                      <span className="truncate font-serif text-xs font-semibold">
                        {(stackBooks[2] ?? stackBooks[0]).title}
                      </span>
                      <span className="ml-2 font-mono text-[10px] opacity-70">
                        {shortCodeBadge(
                          (stackBooks[2] ?? stackBooks[0]).preferred_language
                        )}
                      </span>
                    </div>
                    <div className="mx-auto flex h-10 w-11/12 rotate-1 items-center justify-between rounded-lg bg-sage px-4 text-white shadow-sm">
                      <span className="truncate font-serif text-sm font-semibold">
                        {(stackBooks[1] ?? stackBooks[0]).title}
                      </span>
                      <span className="ml-2 font-mono text-[10px] opacity-85">
                        {shortCodeBadge(
                          (stackBooks[1] ?? stackBooks[0]).preferred_language
                        )}
                      </span>
                    </div>
                    <div className="flex h-11 w-full items-center justify-between rounded-lg bg-terracotta px-4 text-white shadow-md">
                      <span className="truncate font-serif text-sm font-semibold">
                        {stackBooks[0].title}
                      </span>
                      <span className="ml-2 font-mono text-[10px] opacity-90">
                        {shortCodeBadge(stackBooks[0].preferred_language)}
                      </span>
                    </div>
                  </>
                ) : (
                  <p className="py-4 text-center font-mono text-xs text-white/75">
                    Add your first book to build your stack.
                  </p>
                )}
              </div>
            </div>
          </div>
        </section>

        {/* Language Filter Chip Row */}
        <section
          aria-label="Language filters"
          className="flex flex-wrap items-center gap-2.5"
        >
          <button
            type="button"
            onClick={() => setSelectedFilter("all")}
            className={`rounded-full px-4 py-2 text-sm font-medium transition-all ${
              selectedFilter === "all"
                ? "bg-ink text-white"
                : "border border-warm bg-card text-muted-ink hover:bg-terracotta-tint hover:text-ink"
            }`}
          >
            All
          </button>

          {filterCodes.map((code) => (
            <button
              key={code}
              type="button"
              onClick={() => setSelectedFilter(code)}
              className={`rounded-full px-4 py-2 text-sm font-medium transition-all ${
                selectedFilter === code
                  ? "bg-ink text-white"
                  : "border border-warm bg-card text-muted-ink hover:bg-terracotta-tint hover:text-ink"
              }`}
            >
              {LANGUAGE_LABEL_MAP[code]}
            </button>
          ))}
        </section>

        {/* Bookshelf Grid */}
        <section aria-label="Your Bookshelf">
          {booksError ? (
            <div className="rounded-2xl border border-terracotta/40 bg-terracotta-tint p-6 font-mono text-sm text-terracotta">
              {booksError}
            </div>
          ) : booksLoading ? (
            <p className="font-mono text-xs text-muted-ink">
              Loading your shelf...
            </p>
          ) : (
            <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
              {filteredBooks.map((book, index) => (
                <BookCard key={book.id} book={book} colorIndex={index} />
              ))}

              <button
                type="button"
                onClick={openAddBookModal}
                className="group flex min-h-[260px] flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed border-warm bg-paper/50 p-6 text-center transition-all duration-200 hover:border-terracotta/50 hover:bg-card"
              >
                <div className="flex h-12 w-12 items-center justify-center rounded-full bg-terracotta-tint text-2xl font-light text-terracotta transition-transform group-hover:scale-105">
                  +
                </div>
                <span className="font-serif text-lg font-semibold text-ink">
                  Add another book to your shelf
                </span>
                <span className="max-w-[230px] text-xs text-muted-ink">
                  Pick your spoken language and start an active bilingual voice
                  loop.
                </span>
              </button>
            </div>
          )}
        </section>
      </main>

      {/* Add Book Modal */}
      {modalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-label="Add Book"
        >
          <div className="w-full max-w-md rounded-2xl border border-warm bg-paper p-6 shadow-2xl">
            <div className="flex items-center justify-between border-b border-warm pb-3">
              <h2 className="font-serif text-2xl font-semibold text-ink">
                Add a Book
              </h2>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded-full border border-warm bg-card px-3 py-1 font-mono text-xs transition-colors hover:border-terracotta hover:text-terracotta"
              >
                Close
              </button>
            </div>

            <form onSubmit={handleAddBook} className="mt-5 space-y-4">
              <div>
                <label
                  htmlFor="book-title"
                  className="block font-mono text-[11px] font-medium uppercase tracking-wider text-muted-ink"
                >
                  Title
                </label>
                <input
                  id="book-title"
                  type="text"
                  required
                  maxLength={200}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., Atomic Habits"
                  className="mt-1.5 w-full rounded-xl border border-warm bg-card px-3.5 py-2.5 text-sm text-ink outline-none focus:border-terracotta"
                />
              </div>

              <div>
                <label
                  htmlFor="book-author"
                  className="block font-mono text-[11px] font-medium uppercase tracking-wider text-muted-ink"
                >
                  Author
                </label>
                <input
                  id="book-author"
                  type="text"
                  maxLength={150}
                  value={author}
                  onChange={(e) => setAuthor(e.target.value)}
                  placeholder="e.g., James Clear"
                  className="mt-1.5 w-full rounded-xl border border-warm bg-card px-3.5 py-2.5 text-sm text-ink outline-none focus:border-terracotta"
                />
              </div>

              <div>
                <label
                  htmlFor="book-language"
                  className="block font-mono text-[11px] font-medium uppercase tracking-wider text-muted-ink"
                >
                  Preferred Spoken Language
                </label>
                <select
                  id="book-language"
                  value={preferredLanguage}
                  onChange={(e) =>
                    setPreferredLanguage(e.target.value as LanguageCode)
                  }
                  className="mt-1.5 w-full rounded-xl border border-warm bg-card px-3.5 py-2.5 text-sm text-ink outline-none focus:border-terracotta"
                >
                  {SUPPORTED_LANGUAGES.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.label}
                    </option>
                  ))}
                </select>
              </div>

              {formError && (
                <p className="rounded-xl border border-terracotta/40 bg-terracotta-tint p-3 font-mono text-xs text-terracotta">
                  {formError}
                </p>
              )}

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="rounded-full border border-warm bg-card px-4 py-2 text-sm text-muted-ink transition-colors hover:border-ink hover:text-ink"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-full bg-terracotta px-5 py-2 text-sm font-semibold text-white transition-all hover:bg-ink disabled:opacity-60"
                >
                  {submitting ? "Saving..." : "Save Book →"}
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
