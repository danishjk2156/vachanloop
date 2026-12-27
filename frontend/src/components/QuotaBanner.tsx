"use client";

interface QuotaBannerProps {
  message: string;
  resetsAt?: string | null;
  onDismiss?: () => void;
}

export function QuotaBanner({
  message,
  resetsAt,
  onDismiss,
}: QuotaBannerProps) {
  let formattedReset = "";
  if (resetsAt) {
    try {
      formattedReset = new Date(resetsAt).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      formattedReset = resetsAt;
    }
  }

  return (
    <div
      role="alert"
      className="flex items-start justify-between gap-3 rounded-2xl border border-terracotta/40 bg-terracotta-tint px-4 py-3 text-sm text-terracotta"
    >
      <div>
        <p className="font-semibold">Daily Free Beta Limit Reached</p>
        <p className="mt-0.5 text-xs text-ink/80">
          {message}
          {formattedReset ? ` Resets around ${formattedReset}.` : ""}
        </p>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss limit banner"
          className="rounded-full px-2 py-0.5 font-mono text-xs hover:bg-terracotta/15"
        >
          ×
        </button>
      )}
    </div>
  );
}
