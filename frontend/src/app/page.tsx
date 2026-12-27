import Link from "next/link";
import { DemoPreview } from "@/components/DemoPreview";

const STEPS = [
  {
    num: "01",
    title: "Keep reading real paper",
    body: "Snap 1–3 photos of tricky book pages or drop a chapter PDF. SHA-256 caching makes repeat scans instant and free.",
  },
  {
    num: "02",
    title: "Speak your recall out loud",
    body: "Close the book and explain what happened for 15–60 seconds in Hinglish, Tanglish, or any of 11 Indian languages.",
  },
  {
    num: "03",
    title: "Get honest probability feedback",
    body: "See calibrated understanding bars instead of vague chatbot praise, plus a short bilingual voice nudge to close every gap.",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <Link href="/" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-warm bg-terracotta-tint text-terracotta">
            <span className="font-serif text-lg font-bold">V</span>
          </div>
          <span className="font-serif text-2xl font-bold tracking-tight">
            VachanLoop
          </span>
        </Link>

        <nav className="flex items-center gap-3">
          <Link
            href="/library"
            className="rounded-full border border-warm bg-card px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-terracotta-tint"
          >
            Open Library
          </Link>
          <Link
            href="/signup"
            className="rounded-full bg-ink px-5 py-2 text-sm font-semibold text-white transition-all hover:bg-forest"
          >
            Start Reading Free →
          </Link>
        </nav>
      </header>

      <main className="mx-auto max-w-6xl space-y-16 px-6 py-10">
        {/* Hero */}
        <section className="overflow-hidden rounded-3xl bg-forest p-8 text-white shadow-tactile sm:p-14">
          <div className="max-w-2xl space-y-6">
            <span className="inline-flex rounded-full border border-white/15 bg-white/10 px-3.5 py-1 font-mono text-xs text-white/90">
              Free Public Beta · Powered by 7 Sarvam AI Models
            </span>
            <h1 className="font-serif text-4xl font-bold leading-[1.1] tracking-tight sm:text-6xl">
              People who read
              <br />
              <span className="font-semibold italic text-[#F4A68E]">
                remember more out loud.
              </span>
            </h1>
            <p className="text-base leading-relaxed text-white/80 sm:text-lg">
              Turn physical books into active bilingual conversations. Speak
              what you understood in Tanglish, Hinglish, or English—get instant
              micro-bridges, calibrated mastery checks, and 45-second audio
              recaps.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Link
                href="/signup"
                className="rounded-full bg-terracotta px-6 py-3 text-sm font-semibold text-white shadow-tactile transition-all hover:opacity-95"
              >
                Start Reading Free →
              </Link>
              <Link
                href="/library"
                className="rounded-full border border-white/25 bg-white/10 px-6 py-3 text-sm font-medium text-white transition-colors hover:bg-white/20"
              >
                Go to My Shelf
              </Link>
            </div>
          </div>
        </section>

        {/* 3-Step Visual Guide */}
        <section className="space-y-6">
          <div className="text-center">
            <p className="font-mono text-xs uppercase tracking-[0.2em] text-terracotta">
              How It Works
            </p>
            <h2 className="mt-1 font-serif text-3xl font-semibold text-ink sm:text-4xl">
              Three calm steps to deeper recall
            </h2>
          </div>

          <div className="grid gap-6 md:grid-cols-3">
            {STEPS.map((step) => (
              <article
                key={step.num}
                className="rounded-2xl border border-warm bg-card p-6 shadow-tactile"
              >
                <span className="font-mono text-xs font-semibold text-terracotta">
                  {step.num}
                </span>
                <h3 className="mt-2 font-serif text-2xl font-semibold text-ink">
                  {step.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-muted-ink">
                  {step.body}
                </p>
              </article>
            ))}
          </div>
        </section>

        {/* Interactive Zero-Cost Pre-Cached Demo */}
        <section className="space-y-5">
          <div className="text-center">
            <p className="font-mono text-xs uppercase tracking-[0.2em] text-forest">
              Try Before Signing Up
            </p>
            <h2 className="mt-1 font-serif text-3xl font-semibold text-ink">
              See real Tamil + English output from 1984
            </h2>
          </div>
          <DemoPreview />
        </section>
      </main>

      <footer className="mt-16 border-t border-warm py-8 text-center font-mono text-xs text-muted-ink">
        VachanLoop Free Public Beta · Built with Sarvam AI (Document AI,
        EmbeddingGemma 2, Mayura v1, Saaras v4, Prism, 105B, Bulbul v4 Flash,
        Clef)
      </footer>
    </div>
  );
}
