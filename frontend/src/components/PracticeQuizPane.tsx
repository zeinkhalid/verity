"use client";

import { useEffect, useState } from "react";
import type { QuizQuestion, QuizSet, SourceFocusSpan } from "@/lib/types";

interface Props {
  quiz: QuizSet | null;
  generating: boolean;
  hasSources: boolean;
  onGenerate: (topic: string) => void;
  onJumpToSource: (span: SourceFocusSpan) => void;
}

const OPTION_LETTERS = ["A", "B", "C", "D"];

export function PracticeQuizPane({
  quiz,
  generating,
  hasSources,
  onGenerate,
  onJumpToSource,
}: Props) {
  const [topic, setTopic] = useState<string>("");
  const [currentIdx, setCurrentIdx] = useState<number>(0);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [showSummary, setShowSummary] = useState<boolean>(false);

  useEffect(() => {
    setCurrentIdx(0);
    setAnswers({});
    setShowSummary(false);
  }, [quiz?.quiz_id]);

  if (!hasSources) {
    return (
      <div className="my-auto flex flex-col items-center text-center px-6 py-12 space-y-2 animate-fade-up">
        <h2 className="font-editorial text-[28px] text-ink">Practice Quiz</h2>
        <p className="font-body text-body-sm text-ink-secondary max-w-sm">
          Upload or paste your class notes first to generate source-locked practice exam questions.
        </p>
      </div>
    );
  }

  if (generating) {
    return (
      <div className="py-8 space-y-4 animate-fade-up">
        <div className="flex items-center gap-2 text-body-sm text-sage">
          <span className="w-2 h-2 rounded-full bg-sage animate-pulse" />
          <span>Composing practice questions from your sources...</span>
        </div>
        <div className="h-6 w-5/6 rounded-md verity-shimmer" />
        <div className="h-12 w-full rounded-md verity-shimmer" />
        <div className="h-12 w-full rounded-md verity-shimmer" />
        <div className="h-12 w-full rounded-md verity-shimmer" />
      </div>
    );
  }

  const questions = quiz?.questions ?? [];
  const total = questions.length;
  const currentQ: QuizQuestion | undefined = questions[currentIdx];
  const answeredCount = Object.keys(answers).length;
  const correctCount = questions.reduce((acc, q) => {
    return acc + (answers[q.question_id] === q.correct_index ? 1 : 0);
  }, 0);

  function selectOption(q: QuizQuestion, optIdx: number) {
    if (answers[q.question_id] !== undefined) return;
    setAnswers((prev) => ({ ...prev, [q.question_id]: optIdx }));
    onJumpToSource({
      doc_id: q.source_doc_id,
      doc_title: q.source_doc_title,
      start_char: q.start_char,
      end_char: q.end_char,
      quote: q.source_quote,
      tone: optIdx === q.correct_index ? "green" : "orange",
    });
  }

  return (
    <div className="flex flex-col h-full justify-between gap-gutter-lg">
      {/* Top Generator Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onGenerate(topic);
        }}
        className="flex items-center gap-2 bg-surface border border-border rounded-full pl-4 pr-1.5 py-1.5 focus-within:border-sage focus-within:ring-2 focus-within:ring-sage/15 transition-all"
      >
        <input
          type="text"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="Optional topic (or leave blank for full quiz)..."
          className="flex-1 bg-transparent border-0 p-0 font-body text-body-sm text-ink placeholder:text-ink-muted focus:ring-0 focus:outline-none"
        />
        <button
          type="submit"
          className="px-3.5 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md shrink-0 active:scale-[0.98] transition-all"
        >
          {total > 0 ? "New Quiz" : "Generate Quiz"}
        </button>
      </form>

      {/* Main Quiz Area */}
      {total === 0 ? (
        <div className="my-auto flex flex-col items-center text-center px-6 py-10 space-y-4 animate-fade-up">
          <span className="px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
            Practice Quiz
          </span>
          <div className="space-y-1.5 max-w-sm">
            <h3 className="font-editorial text-[30px] leading-tight text-ink">
              Test your <em className="italic">recall</em> before exam day.
            </h3>
            <p className="font-body text-body-sm text-ink-secondary">
              Every question and answer key is grounded directly in your uploaded readings.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onGenerate(topic)}
            className="px-5 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
          >
            Generate 5-Question Quiz
          </button>
        </div>
      ) : showSummary ? (
        <div className="my-auto bg-surface rounded-lg border border-border p-8 text-center space-y-4 animate-fade-up">
          <p className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
            Quiz Complete
          </p>
          <p className="font-editorial text-[48px] leading-none text-ink tabular-nums">
            {correctCount} <span className="text-ink-muted">/</span> {total}
          </p>
          <p className="font-body text-body-sm text-ink-secondary">
            {correctCount === total
              ? "Perfect score — you mastered these notes."
              : correctCount >= Math.ceil(total * 0.7)
              ? "Strong grasp. Review any missed lines in your Source Reader."
              : "Good warmup — revisit Flashcards or retake to lock it in."}
          </p>
          <div className="flex items-center justify-center gap-2.5 pt-2">
            <button
              type="button"
              onClick={() => {
                setAnswers({});
                setCurrentIdx(0);
                setShowSummary(false);
              }}
              className="px-4 py-2 rounded-full bg-card border border-border font-label text-label-md text-ink hover:border-border-strong active:scale-[0.98] transition-all"
            >
              Retake Quiz
            </button>
            <button
              type="button"
              onClick={() => onGenerate(topic)}
              className="px-4 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
            >
              Generate Fresh Quiz
            </button>
          </div>
        </div>
      ) : currentQ ? (
        <div key={currentQ.question_id} className="flex-1 flex flex-col gap-5 animate-fade-up">
          {/* Progress Header */}
          <div className="space-y-2">
            <div className="flex items-center justify-between font-label text-label-md text-ink-secondary">
              <span>
                Question {currentIdx + 1} of {total}
              </span>
              <span className="font-mono text-mono-sm text-sage tabular-nums">
                Score {correctCount}/{answeredCount}
              </span>
            </div>
            <div className="h-1.5 w-full rounded-full bg-surface overflow-hidden border border-border/50">
              <div
                className="h-full rounded-full bg-sage transition-all duration-300 ease-spring"
                style={{ width: `${((currentIdx + 1) / total) * 100}%` }}
              />
            </div>
          </div>

          {/* Question */}
          <h3 className="font-title text-title-md text-ink leading-snug text-pretty">
            {currentQ.question}
          </h3>

          {/* Options */}
          <div className="space-y-2.5">
            {currentQ.options.map((opt, idx) => {
              const chosen = answers[currentQ.question_id];
              const isAnswered = chosen !== undefined;
              const isCorrect = idx === currentQ.correct_index;
              const isChosen = chosen === idx;

              let style =
                "bg-card border-border hover:border-sage hover:bg-sage-soft/45 text-ink";
              let badgeStyle =
                "bg-surface border-border text-ink-secondary";
              if (isAnswered) {
                if (isCorrect) {
                  style =
                    "bg-status-success-bg border-status-success/45 text-status-success";
                  badgeStyle =
                    "bg-status-success border-status-success text-canvas";
                } else if (isChosen && !isCorrect) {
                  style =
                    "bg-status-error-bg border-status-error/45 text-status-error";
                  badgeStyle =
                    "bg-status-error border-status-error text-canvas";
                } else {
                  style =
                    "bg-surface/60 border-border text-ink-muted opacity-70";
                }
              }

              return (
                <button
                  key={idx}
                  type="button"
                  disabled={isAnswered}
                  onClick={() => selectOption(currentQ, idx)}
                  className={`w-full text-left rounded-md border p-3.5 flex items-start gap-3 transition-all duration-state-change active:scale-[0.99] ${style}`}
                >
                  <span
                    className={`w-6 h-6 rounded-full border font-mono text-mono-sm flex items-center justify-center shrink-0 transition-colors ${badgeStyle}`}
                  >
                    {OPTION_LETTERS[idx] ?? idx + 1}
                  </span>
                  <span className="font-body text-body-md leading-snug pt-0.5 text-pretty">
                    {opt}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Post-Answer Explanation & Source Link */}
          {answers[currentQ.question_id] !== undefined && (
            <div className="rounded-md bg-surface border border-border p-4 space-y-2 animate-fade-up">
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`font-label text-label-md ${
                    answers[currentQ.question_id] === currentQ.correct_index
                      ? "text-status-success"
                      : "text-status-error"
                  }`}
                >
                  {answers[currentQ.question_id] === currentQ.correct_index
                    ? "✓ Correct"
                    : "✕ Not quite — from your sources:"}
                </span>
                <button
                  type="button"
                  onClick={() =>
                    onJumpToSource({
                      doc_id: currentQ.source_doc_id,
                      doc_title: currentQ.source_doc_title,
                      start_char: currentQ.start_char,
                      end_char: currentQ.end_char,
                      quote: currentQ.source_quote,
                      tone: "blue",
                    })
                  }
                  className="font-label text-label-md text-sage hover:underline shrink-0"
                >
                  Show in {currentQ.source_doc_title} →
                </button>
              </div>
              <p className="font-body text-body-sm text-ink-secondary leading-relaxed">
                {currentQ.explanation}
              </p>
            </div>
          )}

          {/* Navigation Footer */}
          <div className="mt-auto pt-3 border-t border-border flex items-center justify-between">
            <button
              type="button"
              disabled={currentIdx === 0}
              onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
              className="px-3.5 py-1.5 rounded-full bg-surface border border-border font-label text-label-md text-ink disabled:opacity-40 hover:border-border-strong transition-colors"
            >
              ← Previous
            </button>
            {currentIdx < total - 1 ? (
              <button
                type="button"
                onClick={() => setCurrentIdx((i) => Math.min(total - 1, i + 1))}
                className="px-4 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
              >
                Next →
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setShowSummary(true)}
                className="px-4 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
              >
                Finish Quiz
              </button>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
