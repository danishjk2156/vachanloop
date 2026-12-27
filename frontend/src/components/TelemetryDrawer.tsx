"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchTelemetrySummary, type TelemetrySummary } from "@/lib/api";

interface TelemetryDrawerProps {
  isOpen: boolean;
  onClose: () => void;
}

function formatLatency(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return "0 ms";
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)}s` : `${ms.toFixed(0)} ms`;
}

function formatTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso.slice(11, 19) || iso;
  return parsed.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function TelemetryDrawer({ isOpen, onClose }: TelemetryDrawerProps) {
  const [summary, setSummary] = useState<TelemetrySummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTelemetry = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchTelemetrySummary();
      setSummary(data);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to load telemetry stats"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    void loadTelemetry();
  }, [isOpen, loadTelemetry]);

  if (!isOpen) return null;

  const maxModelLatency = Math.max(
    1,
    ...(summary?.by_model?.map((item) => item.p95_latency_ms || item.avg_latency_ms) ?? [1])
  );

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-ink/35 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Engineering Telemetry"
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-md flex-col border-l border-warm bg-paper shadow-2xl"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-warm bg-card px-6 py-5">
          <div>
            <h2 className="font-serif text-2xl font-semibold text-ink">
              Engineering Telemetry
            </h2>
            <p className="mt-0.5 font-mono text-[11px] uppercase tracking-wider text-sage">
              Live Sarvam AI metrics
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void loadTelemetry()}
              disabled={loading}
              className="rounded-full border border-warm bg-paper px-3 py-1 font-mono text-xs text-ink transition-colors hover:border-forest hover:text-forest disabled:opacity-50"
            >
              {loading ? "Refreshing..." : "Refresh"}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-full border border-warm bg-paper px-3 py-1 font-mono text-xs text-muted-ink transition-colors hover:border-terracotta hover:text-terracotta"
            >
              Close
            </button>
          </div>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          {error && (
            <div className="rounded-xl border border-terracotta/40 bg-terracotta-tint px-4 py-3 font-mono text-xs text-terracotta">
              {error}
            </div>
          )}

          {!summary && loading ? (
            <p className="font-mono text-xs text-muted-ink">
              Loading live metrics...
            </p>
          ) : summary ? (
            <>
              {/* 2x2 KPI Grid */}
              <section className="grid grid-cols-2 gap-3">
                <div className="rounded-2xl border border-warm bg-card p-4 shadow-tactile">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                    Total Calls
                  </div>
                  <div className="mt-1 font-mono text-2xl font-semibold text-ink">
                    {summary.total_calls}
                  </div>
                </div>

                <div className="rounded-2xl border border-warm bg-card p-4 shadow-tactile">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                    Errors
                  </div>
                  <div
                    className={`mt-1 font-mono text-2xl font-semibold ${
                      summary.total_errors > 0
                        ? "text-terracotta"
                        : "text-forest"
                    }`}
                  >
                    {summary.total_errors}
                  </div>
                </div>

                <div className="rounded-2xl border border-warm bg-card p-4 shadow-tactile">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                    Avg Latency
                  </div>
                  <div className="mt-1 font-mono text-xl font-semibold text-ink">
                    {formatLatency(summary.avg_latency_ms)}
                  </div>
                </div>

                <div className="rounded-2xl border border-warm bg-card p-4 shadow-tactile">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                    p95 Latency
                  </div>
                  <div className="mt-1 font-mono text-xl font-semibold text-ink">
                    {formatLatency(summary.p95_latency_ms)}
                  </div>
                </div>
              </section>

              {/* Cache Savings Card */}
              <section className="rounded-2xl border border-forest/20 bg-forest-tint p-4">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-serif text-base font-semibold text-forest">
                    Cache Savings
                  </h3>
                  <span className="rounded-full bg-card/80 px-2.5 py-0.5 font-mono text-[10px] font-medium text-forest">
                    {summary.cache_stats.books_count}{" "}
                    {summary.cache_stats.books_count === 1 ? "book" : "books"}
                  </span>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2.5">
                  <div className="rounded-xl border border-forest/15 bg-card/80 px-3 py-2.5">
                    <div className="font-mono text-lg font-semibold text-forest">
                      {summary.cache_stats.chapters_cached}
                    </div>
                    <div className="text-[11px] font-medium text-ink">
                      Chapters Cached
                    </div>
                    <div className="font-mono text-[9px] uppercase tracking-wider text-muted-ink">
                      SHA-256
                    </div>
                  </div>

                  <div className="rounded-xl border border-forest/15 bg-card/80 px-3 py-2.5">
                    <div className="font-mono text-lg font-semibold text-forest">
                      {summary.cache_stats.chunks_embedded}
                    </div>
                    <div className="text-[11px] font-medium text-ink">
                      Chunks Embedded
                    </div>
                    <div className="font-mono text-[9px] uppercase tracking-wider text-muted-ink">
                      EmbeddingGemma 2
                    </div>
                  </div>

                  <div className="rounded-xl border border-forest/15 bg-card/80 px-3 py-2.5">
                    <div className="font-mono text-lg font-semibold text-forest">
                      {summary.cache_stats.glossary_entries_cached}
                    </div>
                    <div className="text-[11px] font-medium text-ink">
                      Glossary Cached
                    </div>
                    <div className="font-mono text-[9px] uppercase tracking-wider text-muted-ink">
                      Mayura
                    </div>
                  </div>

                  <div className="rounded-xl border border-forest/15 bg-card/80 px-3 py-2.5">
                    <div className="font-mono text-lg font-semibold text-forest">
                      {summary.cache_stats.sessions_saved}
                    </div>
                    <div className="text-[11px] font-medium text-ink">
                      Sessions Saved
                    </div>
                    <div className="font-mono text-[9px] uppercase tracking-wider text-muted-ink">
                      Prism
                    </div>
                  </div>
                </div>
              </section>

              {/* Models Active Breakdown */}
              <section className="rounded-2xl border border-warm bg-card p-4 shadow-tactile">
                <div className="flex items-center justify-between">
                  <h3 className="font-serif text-base font-semibold text-ink">
                    Models Active
                  </h3>
                  <span className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                    {summary.by_model.length} models
                  </span>
                </div>

                {summary.by_model.length === 0 ? (
                  <p className="mt-3 font-mono text-xs text-muted-ink">
                    No Sarvam calls logged yet.
                  </p>
                ) : (
                  <div className="mt-3 space-y-3">
                    {summary.by_model.map((item) => {
                      const barSource =
                        item.p95_latency_ms || item.avg_latency_ms;
                      const widthPct = Math.max(
                        6,
                        Math.min(100, (barSource / maxModelLatency) * 100)
                      );
                      return (
                        <div key={item.model} className="space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate font-mono text-xs font-semibold text-ink">
                              {item.model}
                            </span>
                            <div className="flex shrink-0 items-center gap-1.5">
                              <span className="rounded-full bg-paper px-2 py-0.5 font-mono text-[10px] text-muted-ink">
                                {item.calls}{" "}
                                {item.calls === 1 ? "call" : "calls"}
                              </span>
                              {item.errors > 0 && (
                                <span className="rounded-full bg-terracotta-tint px-2 py-0.5 font-mono text-[10px] font-semibold text-terracotta">
                                  {item.errors} err
                                </span>
                              )}
                            </div>
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-paper">
                            <div
                              className={`h-full rounded-full transition-all ${
                                item.errors > 0 ? "bg-terracotta" : "bg-forest"
                              }`}
                              style={{ width: `${widthPct}%` }}
                            />
                          </div>
                          <div className="flex items-center justify-between font-mono text-[10px] text-muted-ink">
                            <span>avg {formatLatency(item.avg_latency_ms)}</span>
                            <span>p95 {formatLatency(item.p95_latency_ms)}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>

              {/* Recent Calls Log */}
              <section className="rounded-2xl border border-warm bg-card p-4 shadow-tactile">
                <div className="flex items-center justify-between">
                  <h3 className="font-serif text-base font-semibold text-ink">
                    Recent Calls
                  </h3>
                  <span className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                    Last {summary.recent_calls.length}
                  </span>
                </div>

                {summary.recent_calls.length === 0 ? (
                  <p className="mt-3 font-mono text-xs text-muted-ink">
                    API requests will appear here as you use VachanLoop.
                  </p>
                ) : (
                  <div className="mt-3 divide-y divide-warm/70">
                    {summary.recent_calls.map((call) => {
                      const isOk =
                        call.status_code !== null &&
                        call.status_code >= 200 &&
                        call.status_code < 300 &&
                        !call.error_message;
                      const badgeText =
                        call.status_code !== null
                          ? String(call.status_code)
                          : call.error_message
                            ? "ERR"
                            : "—";
                      return (
                        <div
                          key={call.id}
                          className="space-y-1 py-2.5 first:pt-0 last:pb-0"
                        >
                          <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                            <div className="flex min-w-0 items-center gap-2">
                              <span
                                className={`shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                                  isOk
                                    ? "bg-forest-tint text-forest"
                                    : "bg-terracotta-tint text-terracotta"
                                }`}
                              >
                                {badgeText}
                              </span>
                              <span className="truncate font-semibold text-ink">
                                {call.model || call.service}
                              </span>
                            </div>
                            <span className="shrink-0 text-[10px] text-muted-ink">
                              {formatLatency(call.latency_ms)}
                            </span>
                          </div>
                          <div className="flex items-center justify-between gap-2 font-mono text-[10px] text-muted-ink">
                            <span className="truncate">{call.service}</span>
                            <span className="shrink-0">
                              {formatTime(call.created_at)}
                            </span>
                          </div>
                          {call.error_message && (
                            <p className="truncate rounded bg-terracotta-tint/70 px-2 py-1 font-mono text-[10px] text-terracotta">
                              {call.error_message}
                            </p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            </>
          ) : null}
        </div>
      </aside>
    </div>
  );
}
