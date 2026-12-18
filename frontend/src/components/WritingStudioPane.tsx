"use client";

import { useState } from "react";
import { analyzeLiveWriting, polishLiveWriting } from "@/lib/api";
import type {
  WritingAnalysisResponse,
  WritingPolishResponse,
  WritingStyleFlag,
} from "@/lib/types";

interface Props {
  backendOnline: boolean;
}

const TONES: { id: "natural" | "academic" | "concise"; label: string }[] = [
  { id: "natural", label: "Natural" },
  { id: "academic", label: "Academic" },
  { id: "concise", label: "Concise" },
];

function scoreTone(score: number): {
  badge: string;
  text: string;
  bar: string;
} {
  if (score >= 75) {
    return {
      badge: "bg-status-success-bg text-status-success border-status-success/25",
      text: "text-status-success",
      bar: "bg-status-success",
    };
  }
  if (score >= 50) {
    return {
      badge: "bg-status-warning-bg text-status-warning border-status-warning/25",
      text: "text-status-warning",
      bar: "bg-status-warning",
    };
  }
  return {
    badge: "bg-status-error-bg text-status-error border-status-error/25",
    text: "text-status-error",
    bar: "bg-status-error",
  };
}

function renderHighlightedDraft(text: string, flags: WritingStyleFlag[]) {
  if (flags.length === 0) return <span>{text}</span>;

  const segments: React.ReactNode[] = [];
  let cursor = 0;

  for (let i = 0; i < flags.length; i++) {
    const f = flags[i];
    if (f.start_char < cursor || f.end_char > text.length) continue;
    if (f.start_char > cursor) {
      segments.push(<span key={`t-${i}`}>{text.slice(cursor, f.start_char)}</span>);
    }
    const markClass =
      f.category === "ai_cliche"
        ? "bg-status-error-bg text-status-error px-1 py-0.5 rounded-sm"
        : "bg-status-warning-bg text-status-warning px-1 py-0.5 rounded-sm";
    segments.push(
      <mark key={`f-${i}`} title={f.suggestion} className={markClass}>
        {text.slice(f.start_char, f.end_char)}
      </mark>
    );
    cursor = f.end_char;
  }

  if (cursor < text.length) {
    segments.push(<span key="tail">{text.slice(cursor)}</span>);
  }
  return segments;
}

export function WritingStudioView({ backendOnline }: Props) {
  const [draft, setDraft] = useState<string>("");
  const [tone, setTone] = useState<"natural" | "academic" | "concise">("natural");
  const [analysis, setAnalysis] = useState<WritingAnalysisResponse | null>(null);
  const [polishResult, setPolishResult] = useState<WritingPolishResponse | null>(null);
  const [busy, setBusy] = useState<"analyze" | "polish" | null>(null);
  const [copied, setCopied] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [mobileView, setMobileView] = useState<"editor" | "report">("editor");

  const wordCount = draft.trim() ? draft.trim().split(/\s+/).length : 0;

  async function handleAnalyze() {
    if (!backendOnline || draft.trim().length < 10) return;
    setBusy("analyze");
    setError(null);
    setPolishResult(null);
    setMobileView("report");
    try {
      const res = await analyzeLiveWriting(draft.trim());
      setAnalysis(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not analyze writing.");
      setMobileView("editor");
    } finally {
      setBusy(null);
    }
  }

  async function handlePolish() {
    if (!backendOnline || draft.trim().length < 10) return;
    setBusy("polish");
    setError(null);
    setMobileView("report");
    try {
      const res = await polishLiveWriting(draft.trim(), tone);
      setPolishResult(res);
      setAnalysis(res.before_analysis);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not polish draft.");
      setMobileView("editor");
    } finally {
      setBusy(null);
    }
  }

  async function handleCopy() {
    if (!polishResult) return;
    await navigator.clipboard.writeText(polishResult.polished_text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  const activeScore = polishResult ? polishResult.after_analysis : analysis;
  const activeStyle = activeScore ? scoreTone(activeScore.naturalness_score) : null;

  return (
    <div className="flex-1 min-w-0 min-h-0 flex flex-col lg:flex-row gap-2 sm:gap-gutter-lg overflow-hidden">
      {/* Mobile Editor / Report Switcher so panes never crush each other */}
      <div className="lg:hidden shrink-0 flex items-center justify-center px-1">
        <div className="grid grid-cols-2 w-full max-w-sm rounded-full bg-surface border border-border p-0.5 text-[12px]">
          <button
            type="button"
            onClick={() => setMobileView("editor")}
            className={`py-1.5 rounded-full font-label transition-colors ${
              mobileView === "editor"
                ? "bg-card text-ink border border-border shadow-editorial"
                : "text-ink-secondary"
            }`}
          >
            Draft Editor
          </button>
          <button
            type="button"
            onClick={() => setMobileView("report")}
            className={`py-1.5 rounded-full font-label transition-colors ${
              mobileView === "report"
                ? "bg-card text-ink border border-border shadow-editorial"
                : "text-ink-secondary"
            }`}
          >
            {activeScore ? `Report (${activeScore.naturalness_score}/100)` : "Style Report"}
          </button>
        </div>
      </div>

      {/* CENTER PANE — Editorial Draft Editor */}
      <section
        aria-label="Writing Editor"
        className={`${
          mobileView !== "editor" ? "hidden lg:flex" : "flex"
        } flex-1 lg:flex-none w-full lg:w-[45%] shrink-0 bg-card rounded-lg border border-border shadow-editorial flex-col min-w-0 min-h-0 overflow-hidden`}
      >
        <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-border flex items-center justify-between gap-2 shrink-0">
          <div>
            <h2 className="font-title text-title-sm text-ink">Writing Studio</h2>
            <p className="font-body text-[12px] text-ink-secondary">
              AI-style pattern checker &amp; natural voice polisher
            </p>
          </div>
          <span className="font-mono text-[11px] text-ink-muted tabular-nums">
            {wordCount} words
          </span>
        </div>

        <div className="flex-1 overflow-y-auto p-4 sm:p-6 flex flex-col gap-4">
          {error && (
            <div className="rounded-md bg-status-error-bg border border-status-error/25 px-3.5 py-2.5 font-body text-body-sm text-status-error animate-pop-in">
              {error}
            </div>
          )}

          <textarea
            rows={8}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Paste an essay paragraph, reflection, or draft here (min 10 characters)..."
            className="w-full flex-1 min-h-[180px] rounded-md bg-surface border border-border p-3.5 sm:p-4 font-body text-[16px] sm:text-body-md text-ink placeholder:text-ink-muted focus:border-sage focus:ring-2 focus:ring-sage/15 focus:outline-none resize-none transition-all"
          />

          {/* Highlighted Robotic Patterns Preview */}
          {analysis && analysis.flags.length > 0 && (
            <div className="rounded-md border border-border bg-surface/75 p-4 space-y-2 animate-fade-up">
              <div className="flex items-center justify-between">
                <span className="font-label text-[11px] uppercase tracking-[0.08em] text-terracotta">
                  Flagged Phrases · {analysis.flags.length}
                </span>
                <span className="font-body text-[11px] text-ink-muted">
                  Hover highlight for note
                </span>
              </div>
              <p className="font-body text-body-sm text-ink leading-relaxed text-pretty">
                {renderHighlightedDraft(draft.trim(), analysis.flags)}
              </p>
            </div>
          )}
        </div>

        {/* Bottom Controls: Tone Picker + Check Style / Polish Naturally */}
        <div className="p-3 sm:p-4 border-t border-border bg-card shrink-0">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5">
            <div className="grid grid-cols-3 sm:inline-flex items-center p-0.5 rounded-full bg-surface border border-border">
              {TONES.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTone(t.id)}
                  className={`px-3 py-1.5 sm:py-1 rounded-full font-label text-[12px] transition-colors ${
                    tone === t.id
                      ? "bg-card text-ink border border-border shadow-editorial"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-2 sm:flex items-center gap-2">
              <button
                type="button"
                disabled={!backendOnline || busy !== null || draft.trim().length < 10}
                onClick={handleAnalyze}
                className="px-3.5 py-2 sm:py-1.5 rounded-full bg-surface border border-border font-label text-label-md text-ink hover:border-border-strong active:scale-[0.98] disabled:opacity-40 transition-all"
              >
                {busy === "analyze" ? "Checking..." : "Check Style"}
              </button>
              <button
                type="button"
                disabled={!backendOnline || busy !== null || draft.trim().length < 10}
                onClick={handlePolish}
                className="px-4 py-2 sm:py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] disabled:opacity-40 transition-all"
              >
                {busy === "polish" ? "Polishing..." : "Polish Naturally"}
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* RIGHT PANE — Stylometric Report & Polished Output */}
      <section
        aria-label="Writing Analysis and Polished Output"
        className={`${
          mobileView !== "report" ? "hidden lg:flex" : "flex"
        } flex-1 min-w-0 min-h-0 bg-card rounded-lg border border-border shadow-editorial flex-col overflow-hidden`}
      >
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-5">
          {busy ? (
            <div className="py-6 space-y-4 animate-fade-up">
              <div className="flex items-center gap-2 text-body-sm text-sage">
                <span className="w-2 h-2 rounded-full bg-sage animate-pulse" />
                <span>
                  {busy === "polish"
                    ? "Rewriting for clear, natural voice..."
                    : "Measuring burstiness, lexical variety, and phrasing patterns..."}
                </span>
              </div>
              <div className="h-24 w-full rounded-lg verity-shimmer" />
              <div className="h-36 w-full rounded-lg verity-shimmer" />
            </div>
          ) : !activeScore || !activeStyle ? (
            <div className="h-full flex flex-col items-center justify-center text-center px-6 space-y-3 animate-fade-up">
              <span className="px-3 py-1 rounded-full bg-terracotta-soft text-terracotta font-label text-[11px] uppercase tracking-[0.06em]">
                Editorial Critique
              </span>
              <p className="font-editorial text-[30px] leading-tight text-ink">
                Write like a <em className="italic">person</em>, not a template.
              </p>
              <p className="font-body text-body-sm text-ink-secondary max-w-sm leading-relaxed">
                Paste your draft on the left and select <strong className="text-ink font-medium">Check Style</strong> to inspect sentence rhythm and clichés, or <strong className="text-ink font-medium">Polish Naturally</strong> for a cleaner revision.
              </p>
            </div>
          ) : (
            <div className="space-y-5 animate-fade-up">
              {/* Score Header Card */}
              <div className="rounded-lg border border-border bg-surface p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                      Naturalness Score
                    </p>
                    <div className="flex items-baseline gap-2.5 mt-1">
                      <span
                        className={`font-editorial text-[42px] leading-none tabular-nums ${activeStyle.text}`}
                      >
                        {activeScore.naturalness_score}
                        <span className="font-body text-body-sm text-ink-muted">/100</span>
                      </span>
                      {polishResult && (
                        <span className="font-mono text-mono-sm text-sage bg-sage-soft border border-sage/20 px-2.5 py-0.5 rounded-full">
                          {polishResult.before_analysis.naturalness_score} →{" "}
                          {polishResult.after_analysis.naturalness_score}
                        </span>
                      )}
                    </div>
                  </div>
                  <span
                    className={`px-3 py-1 rounded-full border font-label text-label-md ${activeStyle.badge}`}
                  >
                    {activeScore.style_label}
                  </span>
                </div>

                {/* Progress Bar */}
                <div className="h-1.5 w-full rounded-full bg-card border border-border/60 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ease-spring ${activeStyle.bar}`}
                    style={{ width: `${activeScore.naturalness_score}%` }}
                  />
                </div>

                {/* 4 Measurable Stylometric Tiles */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  <div className="rounded-md bg-card border border-border p-3">
                    <p className="font-label text-[11px] text-ink-muted">Burstiness</p>
                    <p className="mt-0.5 font-mono text-title-sm text-ink tabular-nums">
                      {activeScore.metrics.burstiness_score}%
                    </p>
                  </div>
                  <div className="rounded-md bg-card border border-border p-3">
                    <p className="font-label text-[11px] text-ink-muted">Vocab Variety</p>
                    <p className="mt-0.5 font-mono text-title-sm text-ink tabular-nums">
                      {activeScore.metrics.lexical_diversity}%
                    </p>
                  </div>
                  <div className="rounded-md bg-card border border-border p-3">
                    <p className="font-label text-[11px] text-ink-muted">AI Clichés</p>
                    <p className="mt-0.5 font-mono text-title-sm text-ink tabular-nums">
                      {activeScore.metrics.cliche_count}
                    </p>
                  </div>
                  <div className="rounded-md bg-card border border-border p-3">
                    <p className="font-label text-[11px] text-ink-muted">Avg Sentence</p>
                    <p className="mt-0.5 font-mono text-title-sm text-ink tabular-nums">
                      {activeScore.metrics.avg_sentence_length}w
                    </p>
                  </div>
                </div>
              </div>

              {/* Polished Rewrite Card */}
              {polishResult && (
                <div className="rounded-lg border border-sage/30 bg-sage-soft/75 p-5 space-y-3 animate-fade-up">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-title text-title-sm text-sage capitalize">
                      Polished Revision · {polishResult.tone}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setDraft(polishResult.polished_text);
                          setAnalysis(polishResult.after_analysis);
                          setPolishResult(null);
                          setMobileView("editor");
                        }}
                        className="px-3 py-1 rounded-full bg-card border border-border font-label text-[12px] text-ink hover:border-border-strong transition-colors"
                      >
                        Use as Draft
                      </button>
                      <button
                        type="button"
                        onClick={handleCopy}
                        className="px-3.5 py-1 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-[12px] active:scale-[0.97] transition-all"
                      >
                        {copied ? "✓ Copied" : "Copy"}
                      </button>
                    </div>
                  </div>
                  <p className="whitespace-pre-wrap font-body text-body-md text-ink leading-[1.7] text-pretty">
                    {polishResult.polished_text}
                  </p>
                </div>
              )}

              {/* Actionable Notes */}
              <div className="space-y-2">
                <h3 className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                  Editorial Notes
                </h3>
                <ul className="space-y-2">
                  {activeScore.tips.map((tip, i) => (
                    <li
                      key={i}
                      className="rounded-md bg-surface border border-border px-3.5 py-2.5 font-body text-body-sm text-ink"
                    >
                      {tip}
                    </li>
                  ))}
                </ul>
              </div>

              {/* Transparent Disclaimer */}
              <p className="font-body text-[11px] text-ink-muted pt-3 border-t border-border">
                {activeScore.disclaimer}
              </p>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
