"use client";

import { useState } from "react";
import type { FeynmanGradeResponse, FeynmanPoint, SourceFocusSpan } from "@/lib/types";

interface Props {
  result: FeynmanGradeResponse | null;
  grading: boolean;
  hasSources: boolean;
  onGrade: (topic: string, explanation: string) => void;
  onReset: () => void;
  onJumpToSource: (span: SourceFocusSpan) => void;
}

export function FeynmanPane({
  result,
  grading,
  hasSources,
  onGrade,
  onReset,
  onJumpToSource,
}: Props) {
  const [topic, setTopic] = useState<string>("");
  const [explanation, setExplanation] = useState<string>("");
  const [showModelAnswer, setShowModelAnswer] = useState<boolean>(false);

  const wordCount = explanation.trim() ? explanation.trim().split(/\s+/).length : 0;

  function jumpPoint(pt: FeynmanPoint, tone: "green" | "orange" | "red") {
    if (
      pt.source_doc_id &&
      pt.source_doc_title &&
      pt.start_char != null &&
      pt.end_char != null &&
      pt.source_quote
    ) {
      onJumpToSource({
        doc_id: pt.source_doc_id,
        doc_title: pt.source_doc_title,
        start_char: pt.start_char,
        end_char: pt.end_char,
        quote: pt.source_quote,
        tone,
      });
    }
  }

  if (!hasSources) {
    return (
      <div className="my-auto flex flex-col items-center text-center px-6 py-12 space-y-2 animate-fade-up">
        <h2 className="font-editorial text-[28px] text-ink">Explain-It-Back</h2>
        <p className="font-body text-body-sm text-ink-secondary max-w-sm">
          Upload your class notes first so VERITY can grade your from-memory explanation against your actual readings.
        </p>
      </div>
    );
  }

  if (grading) {
    return (
      <div className="py-8 space-y-4 animate-fade-up">
        <div className="flex items-center gap-2 text-body-sm text-sage">
          <span className="w-2 h-2 rounded-full bg-sage animate-pulse" />
          <span>Checking your memory recall against your sources...</span>
        </div>
        <div className="h-6 w-2/3 rounded-md verity-shimmer" />
        <div className="h-20 w-full rounded-md verity-shimmer" />
        <div className="h-20 w-full rounded-md verity-shimmer" />
      </div>
    );
  }

  if (result) {
    const badgeCls =
      result.score >= 85
        ? "bg-status-success-bg text-status-success border-status-success/30"
        : result.score >= 65
        ? "bg-sage-soft text-sage border-sage/30"
        : result.score >= 45
        ? "bg-status-warning-bg text-status-warning border-status-warning/30"
        : "bg-status-error-bg text-status-error border-status-error/30";

    return (
      <div className="flex flex-col gap-4 animate-fade-up">
        {/* Readiness Score Card */}
        <div className="rounded-lg bg-surface border border-border p-5 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                Feynman Recall Grade · {result.topic}
              </p>
              <div className="flex items-baseline gap-2.5 mt-1">
                <span className="font-editorial text-[42px] leading-none text-ink tabular-nums">
                  {result.score}
                </span>
                <span className="font-mono text-mono-sm text-ink-muted">/ 100</span>
                <span className={`px-2.5 py-0.5 rounded-full border font-label text-[11px] ${badgeCls}`}>
                  {result.readiness_label}
                </span>
              </div>
            </div>
            <button
              type="button"
              onClick={() => {
                setShowModelAnswer(false);
                onReset();
              }}
              className="px-3.5 py-1.5 rounded-full bg-card border border-border hover:border-border-strong font-label text-label-md text-ink transition-colors"
            >
              Try Again
            </button>
          </div>
          <p className="font-body text-body-sm text-ink-secondary leading-relaxed">
            {result.verdict_summary}
          </p>
        </div>

        {/* Nailed Points */}
        {result.nailed_points.length > 0 && (
          <div className="rounded-md bg-status-success-bg/70 border border-status-success/25 p-4 space-y-2">
            <h4 className="font-label text-[11.5px] uppercase tracking-[0.06em] text-status-success">
              ✓ What You Nailed ({result.nailed_points.length})
            </h4>
            <ul className="space-y-2">
              {result.nailed_points.map((pt, i) => (
                <li key={i} className="flex items-start justify-between gap-2.5 text-body-sm text-ink">
                  <span className="leading-snug">{pt.point}</span>
                  {pt.source_doc_id && (
                    <button
                      type="button"
                      onClick={() => jumpPoint(pt, "green")}
                      className="font-label text-[11.5px] text-status-success hover:underline shrink-0"
                    >
                      Source →
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Missed Exam Points */}
        {result.missed_points.length > 0 && (
          <div className="rounded-md bg-status-warning-bg/80 border border-status-warning/25 p-4 space-y-2">
            <h4 className="font-label text-[11.5px] uppercase tracking-[0.06em] text-status-warning">
              ! Missed Exam Details ({result.missed_points.length})
            </h4>
            <ul className="space-y-2">
              {result.missed_points.map((pt, i) => (
                <li key={i} className="flex items-start justify-between gap-2.5 text-body-sm text-ink">
                  <span className="leading-snug">{pt.point}</span>
                  {pt.source_doc_id && (
                    <button
                      type="button"
                      onClick={() => jumpPoint(pt, "orange")}
                      className="font-label text-[11.5px] text-status-warning hover:underline shrink-0"
                    >
                      Inspect →
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Inaccuracies */}
        {result.inaccuracies.length > 0 && (
          <div className="rounded-md bg-status-error-bg/80 border border-status-error/25 p-4 space-y-2">
            <h4 className="font-label text-[11.5px] uppercase tracking-[0.06em] text-status-error">
              ✕ Inaccuracies to Fix ({result.inaccuracies.length})
            </h4>
            <ul className="space-y-2.5">
              {result.inaccuracies.map((pt, i) => (
                <li key={i} className="space-y-1 text-body-sm">
                  <div className="flex items-start justify-between gap-2.5 text-ink">
                    <span className="leading-snug">{pt.point}</span>
                    {pt.source_doc_id && (
                      <button
                        type="button"
                        onClick={() => jumpPoint(pt, "red")}
                        className="font-label text-[11.5px] text-status-error hover:underline shrink-0"
                      >
                        Proof →
                      </button>
                    )}
                  </div>
                  {pt.correction && (
                    <p className="text-[12.5px] text-status-error/90 leading-snug">
                      Fix: {pt.correction}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Collapsible Model Answer */}
        {result.model_answer && (
          <div className="rounded-md bg-surface border border-border overflow-hidden">
            <button
              type="button"
              onClick={() => setShowModelAnswer((v) => !v)}
              className="w-full px-4 py-2.5 flex items-center justify-between text-left font-label text-label-md text-sage hover:bg-sage-soft/40 transition-colors"
            >
              <span>A+ Source-Grounded Model Answer</span>
              <span>{showModelAnswer ? "▾" : "▸"}</span>
            </button>
            {showModelAnswer && (
              <div className="px-4 pb-4 pt-1 font-body text-body-sm text-ink leading-relaxed border-t border-border/60">
                {result.model_answer}
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (topic.trim().length < 2 || explanation.trim().length < 15) return;
        onGrade(topic, explanation);
      }}
      className="flex flex-col flex-1 gap-4 animate-fade-up"
    >
      <div className="space-y-1">
        <span className="inline-block px-2.5 py-0.5 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
          Feynman Method · Active Recall
        </span>
        <h3 className="font-editorial text-[26px] leading-tight text-ink">
          Teach it back <em className="italic">from memory</em>.
        </h3>
        <p className="font-body text-body-sm text-ink-secondary">
          Don&apos;t peek at your notes. Explain a concept in your own words (English or Taglish) — VERITY grades what you nailed, what you forgot, and any errors against your exact sources.
        </p>
      </div>

      <div className="space-y-1.5">
        <label className="block font-label text-[11.5px] uppercase tracking-[0.06em] text-ink-muted">
          Topic or Exam Question
        </label>
        <input
          type="text"
          required
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="e.g. How naps affect memory after total sleep deprivation"
          className="w-full bg-surface border border-border rounded-md px-3.5 py-2.5 sm:py-2 font-body text-[16px] sm:text-body-sm text-ink placeholder:text-ink-muted focus:border-sage focus:ring-2 focus:ring-sage/15 focus:outline-none transition-all"
        />
      </div>

      <div className="flex-1 flex flex-col space-y-1.5 min-h-[170px]">
        <div className="flex items-center justify-between">
          <label className="font-label text-[11.5px] uppercase tracking-[0.06em] text-ink-muted">
            Your Explanation (From Memory)
          </label>
          <span className="font-mono text-[11px] text-ink-muted tabular-nums">
            {wordCount} {wordCount === 1 ? "word" : "words"}
          </span>
        </div>
        <textarea
          required
          rows={6}
          value={explanation}
          onChange={(e) => setExplanation(e.target.value)}
          placeholder="Write everything you remember: key mechanisms, exact numbers/conditions, exceptions, or differences between readings..."
          className="flex-1 w-full bg-surface border border-border rounded-md p-3.5 font-body text-[16px] sm:text-body-sm text-ink placeholder:text-ink-muted focus:border-sage focus:ring-2 focus:ring-sage/15 focus:outline-none resize-none leading-relaxed transition-all"
        />
      </div>

      <div className="flex items-center justify-between gap-2 pt-1">
        <span className="font-body text-[12px] text-ink-muted">
          Minimum 15 characters to grade.
        </span>
        <button
          type="submit"
          disabled={topic.trim().length < 2 || explanation.trim().length < 15}
          className="px-5 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover disabled:opacity-40 font-label text-label-md active:scale-[0.98] transition-all"
        >
          Grade My Recall
        </button>
      </div>
    </form>
  );
}
