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
    pillClass: "bg-status-success-bg text-status-success border border-status-success/20",
    activePillClass:
      "bg-status-success text-canvas border border-status-success",
    sentenceHighlightClass: "bg-status-success-bg/70 border-l-2 border-status-success",
    markClass: "bg-status-success-bg text-ink px-1 py-0.5 rounded-sm",
  },
  DISPUTED: {
    pillLabel: "⇄ Sources Disagree",
    shortLabel: "conflict",
    heading: "Why this claim is disputed",
    pillClass: "bg-status-info-bg text-status-info border border-status-info/20",
    activePillClass:
      "bg-status-info text-canvas border border-status-info",
    sentenceHighlightClass: "bg-status-info-bg/70 border-l-2 border-status-info",
    markClass: "bg-status-info-bg text-ink px-1 py-0.5 rounded-sm",
  },
  SCOPE_DRIFT: {
    pillLabel: "⚠ Missing Context",
    shortLabel: "missing context",
    heading: "Why context is missing",
    pillClass: "bg-status-warning-bg text-status-warning border border-status-warning/20",
    activePillClass:
      "bg-status-warning text-canvas border border-status-warning",
    sentenceHighlightClass: "bg-status-warning-bg/70 border-l-2 border-status-warning",
    markClass: "bg-status-warning-bg text-ink px-1 py-0.5 rounded-sm",
  },
  CONTRADICTED: {
    pillLabel: "✕ Contradicts Source",
    shortLabel: "contradicted",
    heading: "Why this contradicts your sources",
    pillClass: "bg-status-error-bg text-status-error border border-status-error/20",
    activePillClass:
      "bg-status-error text-canvas border border-status-error",
    sentenceHighlightClass: "bg-status-error-bg/70 border-l-2 border-status-error",
    markClass: "bg-status-error-bg text-ink px-1 py-0.5 rounded-sm",
  },
  UNSUPPORTED: {
    pillLabel: "? Not in Sources",
    shortLabel: "unsupported",
    heading: "No supporting evidence found",
    pillClass: "bg-surface text-ink-secondary border border-border",
    activePillClass:
      "bg-cta text-on-cta border border-cta",
    sentenceHighlightClass: "bg-surface border-l-2 border-border-strong",
    markClass: "bg-surface text-ink px-1 py-0.5 rounded-sm",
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
