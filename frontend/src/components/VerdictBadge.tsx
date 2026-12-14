"use client";

import type { VerdictLabel } from "@/lib/types";

export const VERDICT_META: Record<
  VerdictLabel,
  {
    pillLabel: string;
    shortLabel: string;
    heading: string;
    pillClass: string;
    activePillClass: string;
    sentenceHighlightClass: string;
    markClass: string;
  }
> = {
  SUPPORTED: {
    pillLabel: "✓ Verified",
    shortLabel: "verified",
    heading: "Verified by your sources",
    pillClass: "bg-ios-green-tint text-ios-green-text",
    activePillClass:
      "bg-light-surface-panel border border-ios-green/40 text-ios-green-text shadow-sm",
    sentenceHighlightClass: "bg-ios-green-tint/70 border-l-2 border-ios-green",
    markClass: "bg-ios-green-tint text-light-on-surface px-1 py-0.5 rounded-sm",
  },
  DISPUTED: {
    pillLabel: "⇄ Sources Disagree",
    shortLabel: "conflict",
    heading: "Why this claim is disputed",
    pillClass: "bg-ios-indigo-tint text-ios-indigo-text",
    activePillClass:
      "bg-light-surface-panel border border-ios-indigo/40 text-ios-indigo-text shadow-sm",
    sentenceHighlightClass: "bg-ios-indigo-tint/70 border-l-2 border-ios-indigo",
    markClass: "bg-ios-indigo-tint text-light-on-surface px-1 py-0.5 rounded-sm",
  },
  SCOPE_DRIFT: {
    pillLabel: "⚠ Missing Context",
    shortLabel: "missing context",
    heading: "Why context is missing",
    pillClass: "bg-ios-orange-tint text-ios-orange-text",
    activePillClass:
      "bg-light-surface-panel border border-ios-orange/40 text-ios-orange-text shadow-sm",
    sentenceHighlightClass: "bg-ios-orange-tint/70 border-l-2 border-ios-orange",
    markClass: "bg-ios-orange-tint text-light-on-surface px-1 py-0.5 rounded-sm",
  },
  CONTRADICTED: {
    pillLabel: "✕ Contradicts Source",
    shortLabel: "contradicted",
    heading: "Why this contradicts your sources",
    pillClass: "bg-ios-red-tint text-ios-red-text",
    activePillClass:
      "bg-light-surface-panel border border-ios-red/40 text-ios-red-text shadow-sm",
    sentenceHighlightClass: "bg-ios-red-tint/70 border-l-2 border-ios-red",
    markClass: "bg-ios-red-tint text-light-on-surface px-1 py-0.5 rounded-sm",
  },
  UNSUPPORTED: {
    pillLabel: "? Not in Sources",
    shortLabel: "unsupported",
    heading: "No supporting evidence found",
    pillClass: "bg-ios-gray-tint text-light-on-surface-muted",
    activePillClass:
      "bg-light-surface-panel border border-light-outline-strong text-light-on-surface shadow-sm",
    sentenceHighlightClass: "bg-light-surface border-l-2 border-ios-gray",
    markClass: "bg-light-surface-subtle text-light-on-surface px-1 py-0.5 rounded-sm",
  },
};

export function VerdictBadge({
  verdict,
  active = false,
}: {
  verdict: VerdictLabel;
  active?: boolean;
}) {
  const meta = VERDICT_META[verdict];
  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full font-label text-label-md whitespace-nowrap transition-colors duration-state-change ${
        active ? meta.activePillClass : meta.pillClass
      }`}
    >
      {meta.pillLabel}
    </span>
  );
}
