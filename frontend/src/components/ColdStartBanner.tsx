"use client";

interface ColdStartBannerProps {
  visible: boolean;
}

export function ColdStartBanner({ visible }: ColdStartBannerProps) {
  if (!visible) return null;

  return (
    <div
      role="status"
      className="rounded-2xl border border-forest/25 bg-forest-tint px-4 py-2.5 text-center font-mono text-xs text-forest"
    >
      Waking up server… Free-tier cloud backends take ~15–30 seconds after
      idling. Hang tight!
    </div>
  );
}
