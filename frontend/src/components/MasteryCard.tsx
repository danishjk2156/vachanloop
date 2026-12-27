"use client";

import type { MasteryEvaluateResult } from "@/lib/api";

interface MasteryCardProps {
  result: MasteryEvaluateResult;
}

const ACTION_META: Record<
  string,
  { label: string; badgeClass: string; hint: string }
> = {
  advance_chapter: {
    label: "advance_chapter",
    badgeClass: "bg-forest text-white",
    hint: "Strong grasp! Ready to move ahead.",
  },
  socratic_nudge: {
    label: "socratic_nudge",
    badgeClass: "bg-sage-tint text-forest border border-forest/25",
    hint: "Almost there—try explaining the missing causal link.",
  },
  bilingual_analogy: {
    label: "bilingual_analogy",
    badgeClass: "bg-terracotta-tint text-terracotta border border-terracotta/30",
    hint: "A familiar native-language analogy can unlock this idea.",
  },
  revisit_page: {
    label: "revisit_page",
    badgeClass: "bg-blush text-ink border border-terracotta/30",
    hint: "Let's quickly re-read the key section before moving on.",
  },
  clarifying_nudge: {
    label: "clarifying_nudge",
    badgeClass: "bg-paper text-ink border border-warm",
    hint: "Confidence is mixed—share one more concrete detail.",
  },
};

function formatPct(value: number): string {
  const clamped = Math.max(0, Math.min(1, value));
  return `${Math.round(clamped * 100)}%`;
}

function getOrderedEntries(
  probabilities: Record<string, number>,
  order?: string[]
): Array<[string, number]> {
  const entries = Object.entries(probabilities);
  if (!order || order.length === 0) {
    return entries.sort((a, b) => b[1] - a[1]);
  }
  return entries.sort((a, b) => {
    const idxA = order.indexOf(a[0]);
    const idxB = order.indexOf(b[0]);
    if (idxA !== -1 && idxB !== -1) return idxA - idxB;
    if (idxA !== -1) return -1;
    if (idxB !== -1) return 1;
    return a[0].localeCompare(b[0]);
  });
}

function ProbabilityBars({
  title,
  topOption,
  topProbability,
  probabilities,
  orderedKeys,
  barColorClass = "bg-forest",
}: {
  title: string;
  topOption: string;
  topProbability: number;
  probabilities: Record<string, number>;
  orderedKeys?: string[];
  barColorClass?: string;
}) {
  const entries = getOrderedEntries(probabilities, orderedKeys);

  return (
    <div className="rounded-xl border border-warm bg-paper/55 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-mono text-[11px] font-semibold uppercase tracking-wider text-ink">
          {title}
        </h3>
        <span className="rounded-full bg-card px-2.5 py-0.5 font-mono text-[10px] text-muted-ink border border-warm">
          Top: <span className="font-semibold text-ink">{topOption}</span> (
          {formatPct(topProbability)})
        </span>
      </div>

      <div className="mt-3 space-y-2">
        {entries.map(([option, prob]) => {
          const isTop = option === topOption;
          const pct = Math.max(0, Math.min(100, prob * 100));
          return (
            <div key={option} className="space-y-1">
              <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                <span
                  className={
                    isTop ? "font-semibold text-ink" : "text-muted-ink"
                  }
                >
                  {option}
                </span>
                <span
                  className={
                    isTop ? "font-semibold text-ink" : "text-muted-ink"
                  }
                >
                  {formatPct(prob)}
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-warm/70">
                <div
                  className={`h-full rounded-full transition-all duration-300 ${
                    isTop ? barColorClass : "bg-sage/60"
                  }`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function MasteryCard({ result }: MasteryCardProps) {
  const actionMeta = ACTION_META[result.routed_action] ?? {
    label: result.routed_action,
    badgeClass: "bg-ink text-white",
    hint: "Deterministic decision routed from Prism probabilities.",
  };

  return (
    <section className="overflow-hidden rounded-2xl border border-warm bg-card shadow-tactile">
      <div className="h-1.5 w-full bg-forest" />
      <div className="space-y-5 p-6">
        {/* Glass-Box Header */}
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-warm pb-4">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-wider text-forest">
              Feature 4 · Glass-Box Mastery Gate
            </p>
            <h2 className="mt-0.5 font-serif text-2xl font-semibold text-ink">
              Deterministic Routing Breakdown
            </h2>
            <p className="mt-1 text-sm text-muted-ink">{actionMeta.hint}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`rounded-full px-3.5 py-1.5 font-mono text-xs font-semibold ${actionMeta.badgeClass}`}
            >
              {actionMeta.label}
            </span>
            <span className="rounded-full border border-warm bg-paper px-3 py-1.5 font-mono text-xs font-medium text-ink">
              Top prob: {formatPct(result.top_probability)}
            </span>
            {result.confidence_badge && (
              <span className="rounded-full border border-forest/25 bg-forest-tint px-3 py-1.5 font-mono text-[11px] font-medium text-forest">
                {result.confidence_badge}
              </span>
            )}
          </div>
        </div>

        {/* 2x2 Probability Breakdown Grid */}
        <div className="grid gap-4 md:grid-cols-2">
          <ProbabilityBars
            title="comprehension_depth"
            topOption={result.comprehension_depth.top_option}
            topProbability={result.comprehension_depth.top_probability}
            probabilities={result.comprehension_depth.probabilities}
            orderedKeys={["0", "1", "2", "3", "4"]}
            barColorClass="bg-forest"
          />

          <ProbabilityBars
            title="next_action"
            topOption={result.next_action.top_option}
            topProbability={result.next_action.top_probability}
            probabilities={result.next_action.probabilities}
            barColorClass="bg-terracotta"
          />

          <ProbabilityBars
            title="factual_misconception"
            topOption={result.factual_misconception.top_option}
            topProbability={result.factual_misconception.top_probability}
            probabilities={result.factual_misconception.probabilities}
            orderedKeys={["yes", "no"]}
            barColorClass={
              result.factual_misconception.top_option.toLowerCase() === "yes"
                ? "bg-terracotta"
                : "bg-forest"
            }
          />

          <ProbabilityBars
            title="missed_key_causal_link"
            topOption={result.missed_key_causal_link.top_option}
            topProbability={result.missed_key_causal_link.top_probability}
            probabilities={result.missed_key_causal_link.probabilities}
            orderedKeys={["yes", "no"]}
            barColorClass={
              result.missed_key_causal_link.top_option.toLowerCase() === "yes"
                ? "bg-terracotta"
                : "bg-forest"
            }
          />
        </div>

        {/* Expandable Retrieved Chapter Excerpts */}
        <details className="group rounded-xl border border-warm bg-paper/45 px-4 py-3">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 font-mono text-xs font-medium text-ink">
            <span>
              Retrieved Chapter Evidence (top {result.retrieved_chunks.length}{" "}
              chunks)
            </span>
            <span className="text-muted-ink transition-transform group-open:rotate-180">
              ▾
            </span>
          </summary>

          {result.retrieved_chunks.length === 0 ? (
            <p className="mt-3 text-xs text-muted-ink">
              No retrieved excerpts were returned for this evaluation.
            </p>
          ) : (
            <div className="mt-3 space-y-3">
              {result.retrieved_chunks.map((chunk) => (
                <div
                  key={chunk.chunk_id}
                  className="rounded-xl border border-warm bg-card p-3.5"
                >
                  <div className="flex items-center justify-between gap-2 font-mono text-[10px] text-muted-ink">
                    <span>Chunk #{chunk.chunk_index}</span>
                    <span className="rounded-full bg-sage-tint px-2 py-0.5 text-forest">
                      cosine {chunk.score.toFixed(3)}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-ink">
                    {chunk.excerpt}
                  </p>
                </div>
              ))}
            </div>
          )}
        </details>

        {/* Updated Mastery & Rolling Summary Footer */}
        <div className="rounded-xl border border-forest/20 bg-forest-tint p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-forest">
              Updated Book Memory
            </p>
            <span className="rounded-full bg-forest px-3 py-1 font-mono text-xs font-semibold text-white">
              Mastery: {Math.round(result.updated_mastery_pct)}%
            </span>
          </div>
          <p className="mt-2 text-sm leading-relaxed text-ink">
            {result.updated_rolling_summary}
          </p>
        </div>
      </div>
    </section>
  );
}
