"use client";

import { useState } from "react";

const DEMO_BRIDGES = [
  { phrase: "wiped out", translation: "அழிஞ்சிடுச்சு" },
  { phrase: "stuck in memory", translation: "நினைப்பிலேயே மாட்டிக்கிட்ட மாதிரி" },
  { phrase: "blew the Party to atoms", translation: "Party-அயே அழிச்சிட்டாரு" },
  { phrase: "turns up in the wrong stratum", translation: "Wrong stratum-ல வந்துருச்சு" },
  { phrase: "betray him", translation: "அவன betray பண்ணு" },
];

const DEMO_PROBS = [
  { label: "Comprehension Depth (Solid)", pct: 80, bar: "bg-forest" },
  { label: "Factual Misconception", pct: 12, bar: "bg-terracotta" },
  { label: "Missed Causal Link", pct: 24, bar: "bg-sage" },
];

/**
 * Zero-cost interactive demo chapter embedded on the public landing page.
 * Uses pre-cached real output from George Orwell's 1984 (0 API calls, no login needed).
 */
export function DemoPreview() {
  const [tab, setTab] = useState<"bridges" | "mastery">("bridges");

  return (
    <div className="overflow-hidden rounded-3xl border border-warm bg-card shadow-tactile">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-warm bg-paper/80 px-6 py-4">
        <div>
          <span className="font-mono text-[10px] uppercase tracking-wider text-forest">
            Interactive Preview · Zero-Cost Pre-Cached Demo
          </span>
          <h3 className="font-serif text-xl font-semibold text-ink">
            1984 · George Orwell (Tamil + English)
          </h3>
        </div>
        <div className="inline-flex rounded-full border border-warm bg-card p-1">
          <button
            type="button"
            onClick={() => setTab("bridges")}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs font-medium transition-colors ${
              tab === "bridges"
                ? "bg-ink text-white"
                : "text-muted-ink hover:text-ink"
            }`}
          >
            Micro-Bridges
          </button>
          <button
            type="button"
            onClick={() => setTab("mastery")}
            className={`rounded-full px-3.5 py-1.5 font-mono text-xs font-medium transition-colors ${
              tab === "mastery"
                ? "bg-ink text-white"
                : "text-muted-ink hover:text-ink"
            }`}
          >
            Mastery Gate
          </button>
        </div>
      </div>

      <div className="p-6">
        {tab === "bridges" ? (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <span className="rounded-full border border-forest/30 bg-forest-tint px-3 py-1 font-mono text-[11px] font-semibold text-forest">
                Cached · ₹0
              </span>
              <span className="font-mono text-[11px] text-muted-ink">
                mayura:v1 · code-mixed
              </span>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {DEMO_BRIDGES.map((item) => (
                <div
                  key={item.phrase}
                  className="rounded-xl border border-warm bg-paper/60 p-4"
                >
                  <p className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                    English Phrase
                  </p>
                  <p className="mt-0.5 font-serif text-base font-semibold text-ink">
                    {item.phrase}
                  </p>
                  <div className="my-2 h-px bg-warm" />
                  <p className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                    Tanglish Bridge
                  </p>
                  <p className="mt-0.5 text-sm font-medium text-forest">
                    {item.translation}
                  </p>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="rounded-full bg-forest-tint px-3 py-1 font-mono text-xs font-semibold text-forest">
                Routed: advance_chapter
              </span>
              <span className="font-mono text-xs text-muted-ink">
                sarvam-prism · Top prob: 86%
              </span>
            </div>
            <div className="space-y-3">
              {DEMO_PROBS.map((item) => (
                <div key={item.label} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-ink">{item.label}</span>
                    <span className="font-mono font-semibold text-ink">
                      {item.pct}%
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full border border-warm bg-paper">
                    <div
                      className={`h-full rounded-full ${item.bar}`}
                      style={{ width: `${item.pct}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
            <p className="rounded-xl border border-warm bg-paper/70 p-3.5 text-xs text-muted-ink">
              &ldquo;The Party rewrites history down the Memory Hole so people
              never notice reality changing — that&apos;s why Winston fears
              losing his own memory.&rdquo;
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
