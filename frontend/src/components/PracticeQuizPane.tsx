"use client";

import { useEffect, useMemo, useState } from "react";
import type { QuizQuestion, QuizSet, SourceFocusSpan } from "@/lib/types";

interface Props {
  quiz: QuizSet | null;
  generating: boolean;
  hasSources: boolean;
  onGenerate: (topic: string, numQuestions: number) => void;
  onJumpToSource: (span: SourceFocusSpan, openReader?: boolean) => void;
}

const OPTION_LETTERS = ["A", "B", "C", "D"];
const QUESTION_COUNTS = [5, 10, 15] as const;

export function PracticeQuizPane({
  quiz,
  generating,
  hasSources,
  onGenerate,
  onJumpToSource,
}: Props) {
  const [topic, setTopic] = useState<string>("");
  const [numQuestions, setNumQuestions] = useState<number>(5);
  const [currentIdx, setCurrentIdx] = useState<number>(0);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [drillIds, setDrillIds] = useState<string[] | null>(null);
  const [showSummary, setShowSummary] = useState<boolean>(false);

  useEffect(() => {
    setCurrentIdx(0);
    setAnswers({});
    setDrillIds(null);
    setShowSummary(false);
  }, [quiz?.quiz_id]);

  const allQuestions = useMemo(() => quiz?.questions ?? [], [quiz?.questions]);
  const questions = useMemo(() => {
    if (!drillIds) return allQuestions;
    const allowed = new Set(drillIds);
    return allQuestions.filter((q) => allowed.has(q.question_id));
  }, [allQuestions, drillIds]);

  const total = questions.length;
  const currentQ: QuizQuestion | undefined = questions[currentIdx];
  const answeredCount = questions.reduce(
    (acc, q) => acc + (answers[q.question_id] !== undefined ? 1 : 0),
    0
  );
  const correctCount = questions.reduce(
    (acc, q) => acc + (answers[q.question_id] === q.correct_index ? 1 : 0),
    0
  );
  const missedQuestions = useMemo(
    () =>
      questions.filter(
        (q) =>
          answers[q.question_id] !== undefined &&
          answers[q.question_id] !== q.correct_index
      ),
    [questions, answers]
  );

  function selectOption(q: QuizQuestion, optIdx: number) {
    if (answers[q.question_id] !== undefined) return;
    setAnswers((prev) => ({ ...prev, [q.question_id]: optIdx }));
    // Silently sync Source Reader on desktop without yanking mobile users out of the quiz
    onJumpToSource(
      {
        doc_id: q.source_doc_id,
        doc_title: q.source_doc_title,
        start_char: q.start_char,
        end_char: q.end_char,
        quote: q.source_quote,
        tone: optIdx === q.correct_index ? "green" : "orange",
      },
      false
    );
  }

  // Rapid-fire exam keyboard shortcuts: 1-4 / A-D to answer, Enter / ArrowRight to advance
  useEffect(() => {
    if (!currentQ || showSummary || generating) return;
    function onKeyDown(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (!currentQ) return;

      const key = e.key.toLowerCase();
      const idxMap: Record<string, number> = {
        "1": 0,
        "2": 1,
        "3": 2,
        "4": 3,
        a: 0,
        b: 1,
        c: 2,
        d: 3,
      };
      if (key in idxMap) {
        const optIdx = idxMap[key];
        if (optIdx < currentQ.options.length && answers[currentQ.question_id] === undefined) {
          e.preventDefault();
          selectOption(currentQ, optIdx);
        }
        return;
      }

      if (e.key === "Enter" || e.key === "ArrowRight") {
        if (answers[currentQ.question_id] !== undefined || e.key === "ArrowRight") {
          e.preventDefault();
          if (currentIdx < total - 1) {
            setCurrentIdx((i) => Math.min(total - 1, i + 1));
          } else if (answers[currentQ.question_id] !== undefined) {
            setShowSummary(true);
          }
        }
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        setCurrentIdx((i) => Math.max(0, i - 1));
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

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
          <span>Composing {numQuestions} exam-level questions from your sources...</span>
        </div>
        <div className="h-6 w-5/6 rounded-md verity-shimmer" />
        <div className="h-12 w-full rounded-md verity-shimmer" />
        <div className="h-12 w-full rounded-md verity-shimmer" />
        <div className="h-12 w-full rounded-md verity-shimmer" />
      </div>
    );
  }

  const pct = total > 0 ? Math.round((correctCount / total) * 100) : 0;
  const readiness =
    pct >= 85
      ? { label: "Exam Ready", cls: "bg-status-success-bg text-status-success border-status-success/30" }
      : pct >= 65
      ? { label: "Almost There", cls: "bg-status-warning-bg text-status-warning border-status-warning/30" }
      : { label: "Needs Review", cls: "bg-status-error-bg text-status-error border-status-error/30" };

  return (
    <div className="flex flex-col h-full justify-between gap-gutter-lg">
      {/* Top Generator Bar with Question Count Selector */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onGenerate(topic, numQuestions);
        }}
        className="flex flex-col sm:flex-row sm:items-center gap-2 bg-surface border border-border rounded-2xl sm:rounded-full p-2 sm:pl-4 sm:pr-1.5 sm:py-1.5 focus-within:border-sage focus-within:ring-2 focus-within:ring-sage/15 transition-all"
      >
        <input
          type="text"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="Optional exam topic (blank = full quiz)..."
          className="flex-1 min-w-0 bg-transparent border-0 px-1.5 sm:p-0 font-body text-[16px] sm:text-body-sm text-ink placeholder:text-ink-muted focus:ring-0 focus:outline-none"
        />
        <div className="flex items-center justify-between sm:justify-end gap-2">
          <div
            className="inline-flex items-center rounded-full bg-card border border-border p-0.5 shrink-0"
            role="group"
            aria-label="Number of quiz questions"
          >
            {QUESTION_COUNTS.map((cnt) => (
              <button
                key={cnt}
                type="button"
                onClick={() => setNumQuestions(cnt)}
                className={`px-2.5 sm:px-2 py-1 sm:py-0.5 rounded-full font-mono text-[11px] transition-colors ${
                  numQuestions === cnt
                    ? "bg-sage-soft text-sage font-medium"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                {cnt}Q
              </button>
            ))}
          </div>
          <button
            type="submit"
            className="px-4 sm:px-3.5 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md shrink-0 active:scale-[0.98] transition-all"
          >
            {allQuestions.length > 0 ? "New Quiz" : "Generate"}
          </button>
        </div>
      </form>

      {/* Main Quiz Area */}
      {total === 0 ? (
        <div className="my-auto flex flex-col items-center text-center px-6 py-10 space-y-4 animate-fade-up">
          <span className="px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
            Practice Exam Mode
          </span>
          <div className="space-y-1.5 max-w-sm">
            <h3 className="font-editorial text-[30px] leading-tight text-ink">
              Test your <em className="italic">recall</em> before exam day.
            </h3>
            <p className="font-body text-body-sm text-ink-secondary">
              Conceptual, trap-tested exam questions linked directly to your uploaded readings — plus instant weak-spot drilling for anything you miss.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onGenerate(topic, numQuestions)}
            className="px-5 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
          >
            Generate {numQuestions}-Question Exam Quiz
          </button>
        </div>
      ) : showSummary ? (
        <div className="my-auto bg-surface rounded-lg border border-border p-6 space-y-5 animate-fade-up">
          <div className="text-center space-y-2.5">
            <div className="inline-flex items-center gap-2">
              <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                {drillIds ? "Weak-Spot Drill Complete" : "Exam Readiness"}
              </span>
              <span className={`px-2.5 py-0.5 rounded-full border font-label text-[11px] ${readiness.cls}`}>
                {readiness.label} · {pct}%
              </span>
            </div>
            <p className="font-editorial text-[46px] leading-none text-ink tabular-nums">
              {correctCount} <span className="text-ink-muted">/</span> {total}
            </p>
            <p className="font-body text-body-sm text-ink-secondary">
              {missedQuestions.length === 0
                ? "Clean sweep — you locked in every concept in this set."
                : `You missed ${missedQuestions.length} ${missedQuestions.length === 1 ? "question" : "questions"}. Drill them now so they don't cost you points on exam day.`}
            </p>
          </div>

          {/* Missed Questions Review List */}
          {missedQuestions.length > 0 && (
            <div className="bg-card rounded-md border border-border divide-y divide-border text-left max-h-48 overflow-y-auto">
              {missedQuestions.map((mq) => (
                <div key={mq.question_id} className="p-3 flex items-start justify-between gap-3">
                  <div className="min-w-0 space-y-0.5">
                    <p className="font-body text-[12.5px] text-ink leading-snug line-clamp-2">
                      {mq.question}
                    </p>
                    <p className="font-body text-[11.5px] text-status-success">
                      ✓ {mq.options[mq.correct_index]}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      onJumpToSource({
                        doc_id: mq.source_doc_id,
                        doc_title: mq.source_doc_title,
                        start_char: mq.start_char,
                        end_char: mq.end_char,
                        quote: mq.source_quote,
                        tone: "orange",
                      })
                    }
                    className="font-label text-[11.5px] text-sage hover:underline shrink-0 pt-0.5"
                  >
                    Source →
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
            {missedQuestions.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setDrillIds(missedQuestions.map((q) => q.question_id));
                  setAnswers({});
                  setCurrentIdx(0);
                  setShowSummary(false);
                }}
                className="px-4 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
              >
                Drill Missed Only ({missedQuestions.length})
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setDrillIds(null);
                setAnswers({});
                setCurrentIdx(0);
                setShowSummary(false);
              }}
              className="px-4 py-2 rounded-full bg-card border border-border font-label text-label-md text-ink hover:border-border-strong active:scale-[0.98] transition-all"
            >
              Retake Full Quiz
            </button>
            <button
              type="button"
              onClick={() => onGenerate(topic, numQuestions)}
              className={`px-4 py-2 rounded-full font-label text-label-md active:scale-[0.98] transition-all ${
                missedQuestions.length === 0
                  ? "bg-cta text-on-cta hover:bg-cta-hover"
                  : "bg-surface border border-border text-ink hover:border-border-strong"
              }`}
            >
              Generate Fresh {numQuestions}Q
            </button>
          </div>
        </div>
      ) : currentQ ? (
        <div key={currentQ.question_id} className="flex-1 flex flex-col gap-5 animate-fade-up">
          {/* Progress Header */}
          <div className="space-y-2">
            <div className="flex items-center justify-between font-label text-label-md text-ink-secondary">
              <div className="flex items-center gap-2">
                <span>
                  Question {currentIdx + 1} of {total}
                </span>
                {drillIds && (
                  <span className="px-2 py-0.5 rounded-full bg-terracotta-soft text-terracotta text-[11px]">
                    Weak-Spot Drill
                  </span>
                )}
              </div>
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
                    : "✕ Missed — review why:"}
                </span>
                <button
                  type="button"
                  onClick={() =>
                    onJumpToSource(
                      {
                        doc_id: currentQ.source_doc_id,
                        doc_title: currentQ.source_doc_title,
                        start_char: currentQ.start_char,
                        end_char: currentQ.end_char,
                        quote: currentQ.source_quote,
                        tone: "blue",
                      },
                      true
                    )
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
          <div className="mt-auto pt-3 border-t border-border flex items-center justify-between gap-2">
            <button
              type="button"
              disabled={currentIdx === 0}
              onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
              className="px-3.5 py-1.5 rounded-full bg-surface border border-border font-label text-label-md text-ink disabled:opacity-40 hover:border-border-strong transition-colors"
            >
              ← Previous
            </button>
            <span className="hidden sm:inline font-mono text-[11px] text-ink-muted">
              1–4 answer · Enter next
            </span>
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
