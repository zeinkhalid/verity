"use client";

import { useEffect, useMemo, useState } from "react";
import { VERDICT_META, VerdictBadge } from "@/components/VerdictBadge";
import { exportStudySheetMarkdown, printStudySheetPdf } from "@/lib/export";
import type {
  AuditRunArtifact,
  ClaimVerdict,
  ConceptExplainResponse,
  DocumentRecord,
  SourceFocusSpan,
  StudyGuideResponse,
} from "@/lib/types";

export type StudySheetSubMode = "guided" | "eli5" | "cram";

interface Props {
  workspaceName: string;
  documents: DocumentRecord[];
  backendOnline: boolean;
  subMode: StudySheetSubMode;
  onChangeSubMode: (mode: StudySheetSubMode) => void;
  // Guided Lessons ("Little by Little")
  studyGuide: StudyGuideResponse | null;
  guideLoading: boolean;
  onGenerateGuide: (topic: string, maxLessons: number) => void;
  // Concept Explainer ("Explain Like I'm 5")
  conceptResult: ConceptExplainResponse | null;
  conceptLoading: boolean;
  initialConceptQuery?: string;
  onExplainConcept: (concept: string) => void;
  // Classic Quick Cram Study Sheet
  reviewerRun: AuditRunArtifact | null;
  reviewerLoading: boolean;
  reviewerTopic: string;
  onChangeReviewerTopic: (v: string) => void;
  onGenerateReviewer: () => void;
  selectedClaim: ClaimVerdict | null;
  activeSpan: SourceFocusSpan | null;
  onSelectClaim: (cv: ClaimVerdict) => void;
  onJumpToSource: (span: SourceFocusSpan) => void;
}

function extractSuggestedConcepts(documents: DocumentRecord[]): string[] {
  const suggestions: string[] = [];
  const seen = new Set<string>();
  const headingRe = /^#{1,4}\s+(.+?)\s*$/gm;

  for (const doc of documents) {
    let match: RegExpExecArray | null;
    while ((match = headingRe.exec(doc.canonical_text)) !== null) {
      const cleaned = match[1].replace(/\[[^\]]+\]\s*/g, "").trim();
      const key = cleaned.toLowerCase();
      if (cleaned.length >= 4 && cleaned.length <= 64 && !seen.has(key)) {
        seen.add(key);
        suggestions.push(cleaned);
        if (suggestions.length >= 6) return suggestions;
      }
    }
  }

  for (const doc of documents) {
    const cleanTitle = doc.title.replace(/\.(pdf|pptx|docx|md|txt|csv)$/i, "").trim();
    const key = cleanTitle.toLowerCase();
    if (cleanTitle.length >= 3 && !seen.has(key)) {
      seen.add(key);
      suggestions.push(cleanTitle);
      if (suggestions.length >= 5) break;
    }
  }
  return suggestions;
}

export function StudySheetPane({
  workspaceName,
  documents,
  backendOnline,
  subMode,
  onChangeSubMode,
  studyGuide,
  guideLoading,
  onGenerateGuide,
  conceptResult,
  conceptLoading,
  initialConceptQuery = "",
  onExplainConcept,
  reviewerRun,
  reviewerLoading,
  reviewerTopic,
  onChangeReviewerTopic,
  onGenerateReviewer,
  selectedClaim,
  activeSpan,
  onSelectClaim,
  onJumpToSource,
}: Props) {
  // Guided Lessons local state
  const [guideTopic, setGuideTopic] = useState<string>("");
  const [lessonCount, setLessonCount] = useState<number>(6);
  const [activeLessonIdx, setActiveLessonIdx] = useState<number>(0);
  const [lessonViewTab, setLessonViewTab] = useState<"eli5" | "deep" | "memory">("eli5");
  const [showAllLessons, setShowAllLessons] = useState<boolean>(false);
  const [understoodIds, setUnderstoodIds] = useState<Record<string, boolean>>({});

  // ELI5 Concept Studio local state
  const [conceptInput, setConceptInput] = useState<string>(initialConceptQuery);
  const [explainDepth, setExplainDepth] = useState<"eli5" | "steps" | "exam">("eli5");

  useEffect(() => {
    if (initialConceptQuery) {
      setConceptInput(initialConceptQuery);
      setExplainDepth("eli5");
    }
  }, [initialConceptQuery]);

  useEffect(() => {
    setActiveLessonIdx(0);
    setLessonViewTab("eli5");
  }, [studyGuide]);

  const suggestedConcepts = useMemo(
    () => extractSuggestedConcepts(documents),
    [documents]
  );

  const lessons = studyGuide?.lessons ?? [];
  const activeLesson = lessons[activeLessonIdx] ?? null;
  const understoodCount = lessons.filter((l) => understoodIds[l.lesson_id]).length;

  function toggleUnderstood(lessonId: string) {
    setUnderstoodIds((prev) => ({ ...prev, [lessonId]: !prev[lessonId] }));
  }

  return (
    <div className="flex flex-col h-full gap-4">
      {/* Sub-mode switcher: Guided Lessons | Explain Like I'm 5 | Quick Cram */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-border/70">
        <div className="grid grid-cols-3 sm:inline-flex w-full sm:w-auto rounded-full bg-surface border border-border p-0.5 text-[12px]">
          {(
            [
              { id: "guided", label: "Guided Lessons", shortLabel: "Lessons" },
              { id: "eli5", label: "Explain Like I'm 5", shortLabel: "ELI5" },
              { id: "cram", label: "Quick Cram", shortLabel: "Cram" },
            ] as const
          ).map((mode) => (
            <button
              key={mode.id}
              type="button"
              onClick={() => onChangeSubMode(mode.id)}
              className={`px-2.5 sm:px-3 py-1.5 sm:py-1 rounded-full font-label text-center transition-colors ${
                subMode === mode.id
                  ? "bg-card text-ink border border-border shadow-editorial"
                  : "text-ink-secondary hover:text-ink"
              }`}
            >
              <span className="sm:hidden">{mode.shortLabel}</span>
              <span className="hidden sm:inline">{mode.label}</span>
            </button>
          ))}
        </div>
        <span className="hidden sm:inline font-label text-[11px] text-ink-muted uppercase tracking-[0.06em]">
          {subMode === "guided"
            ? "Little by Little"
            : subMode === "eli5"
            ? "Deep Understanding"
            : "Verified Summary"}
        </span>
      </div>

      {/* === MODE 1: GUIDED LESSONS (LITTLE BY LITTLE) === */}
      {subMode === "guided" && (
        <div className="flex flex-col flex-1 gap-4">
          <div className="space-y-2">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                onGenerateGuide(guideTopic, lessonCount);
              }}
              className="flex items-center gap-2 bg-surface border border-border rounded-full pl-4 pr-1.5 py-1.5 focus-within:border-sage focus-within:ring-2 focus-within:ring-sage/15 transition-all"
            >
              <input
                type="text"
                value={guideTopic}
                onChange={(e) => setGuideTopic(e.target.value)}
                disabled={!backendOnline}
                placeholder="Optional chapter or topic (blank = full module)..."
                className="flex-1 min-w-0 bg-transparent border-0 p-0 font-body text-[16px] sm:text-body-sm text-ink placeholder:text-ink-muted focus:ring-0 focus:outline-none disabled:opacity-50"
              />
              <button
                type="submit"
                disabled={!backendOnline || guideLoading}
                className="px-3.5 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover disabled:opacity-40 font-label text-label-md shrink-0 active:scale-[0.98] transition-all"
              >
                {lessons.length > 0 ? "Rebuild Guide" : "Build Lessons"}
              </button>
            </form>

            <div className="flex items-center justify-between gap-2 px-1">
              <div className="flex items-center gap-1.5">
                <span className="font-label text-[11px] uppercase tracking-[0.06em] text-ink-muted">
                  Depth:
                </span>
                <div className="inline-flex rounded-full bg-surface border border-border p-0.5 text-[11px]">
                  {[4, 6, 8].map((n) => (
                    <button
                      key={n}
                      type="button"
                      onClick={() => setLessonCount(n)}
                      className={`px-2.5 py-0.5 rounded-full font-label transition-colors ${
                        lessonCount === n
                          ? "bg-card text-ink border border-border shadow-editorial"
                          : "text-ink-secondary hover:text-ink"
                      }`}
                    >
                      {n} Lessons
                    </button>
                  ))}
                </div>
              </div>
              {lessons.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowAllLessons((v) => !v)}
                  className="font-label text-[11.5px] text-sage hover:underline"
                >
                  {showAllLessons ? "Focus 1 at a time" : "View all lessons"}
                </button>
              )}
            </div>
          </div>

          {guideLoading ? (
            <div className="py-8 space-y-4 animate-fade-up">
              <div className="flex items-center gap-2 text-body-sm text-sage">
                <span className="w-2 h-2 rounded-full bg-sage animate-pulse" />
                <span>Breaking your module into bite-sized lessons with ELI5 analogies...</span>
              </div>
              <div className="h-20 w-full rounded-lg verity-shimmer" />
              <div className="h-44 w-full rounded-lg verity-shimmer" />
            </div>
          ) : lessons.length === 0 ? (
            <div className="my-auto flex flex-col items-center text-center px-6 py-10 space-y-4 animate-fade-up">
              <span className="px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
                Step-by-Step Deep Study
              </span>
              <div className="space-y-1.5 max-w-sm">
                <h3 className="font-editorial text-[30px] leading-tight text-ink">
                  Understand <em className="italic">little by little</em>.
                </h3>
                <p className="font-body text-body-sm text-ink-secondary leading-relaxed">
                  Instead of rushing through a shallow summary, verity breaks your module into ordered lessons — each with an Explain-Like-I&apos;m-5 analogy, step-by-step walkthrough, real example, and memory hook.
                </p>
              </div>
              {backendOnline && (
                <button
                  type="button"
                  onClick={() => onGenerateGuide(guideTopic, lessonCount)}
                  className="px-5 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
                >
                  Start {lessonCount}-Lesson Guided Study
                </button>
              )}
            </div>
          ) : (
            <div className="flex flex-col gap-4">
              {/* Overview + Progress Bar */}
              <div className="rounded-lg bg-surface border border-border p-4 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-label text-[11px] uppercase tracking-[0.08em] text-sage">
                    Module Map
                  </span>
                  <span className="font-mono text-[11.5px] text-ink-secondary tabular-nums">
                    {understoodCount}/{lessons.length} understood
                  </span>
                </div>
                <p className="font-body text-body-sm text-ink leading-relaxed">
                  {studyGuide?.overview}
                </p>
                <div className="h-1.5 w-full rounded-full bg-card overflow-hidden border border-border/60">
                  <div
                    className="h-full rounded-full bg-status-success transition-all duration-300 ease-spring"
                    style={{
                      width: `${lessons.length ? (understoodCount / lessons.length) * 100 : 0}%`,
                    }}
                  />
                </div>
              </div>

              {/* Lesson Stepper Pills (when focused 1-at-a-time) */}
              {!showAllLessons && (
                <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-1">
                  {lessons.map((lesson, i) => {
                    const isCurrent = i === activeLessonIdx;
                    const done = !!understoodIds[lesson.lesson_id];
                    return (
                      <button
                        key={lesson.lesson_id}
                        type="button"
                        onClick={() => {
                          setActiveLessonIdx(i);
                          setLessonViewTab("eli5");
                        }}
                        className={`px-3 py-1 rounded-full font-label text-[12px] shrink-0 border transition-all ${
                          isCurrent
                            ? "bg-cta text-on-cta border-cta"
                            : done
                            ? "bg-status-success-bg border-status-success/30 text-status-success"
                            : "bg-surface border-border text-ink-secondary hover:text-ink hover:border-border-strong"
                        }`}
                      >
                        {done ? "✓ " : ""}
                        Lesson {lesson.lesson_number}
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Active Lesson Card (or All Lessons list) */}
              {(showAllLessons ? lessons : activeLesson ? [activeLesson] : []).map(
                (lesson) => {
                  const done = !!understoodIds[lesson.lesson_id];
                  return (
                    <article
                      key={lesson.lesson_id}
                      className="rounded-lg bg-card border border-border shadow-editorial p-4 sm:p-5 space-y-4 animate-fade-up"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2 pb-3 border-b border-border">
                        <div className="space-y-1">
                          <span className="font-mono text-[11px] uppercase tracking-[0.08em] text-sage">
                            Lesson {lesson.lesson_number} of {lessons.length}
                          </span>
                          <h3 className="font-title text-[19px] leading-snug text-ink">
                            {lesson.title}
                          </h3>
                          <p className="font-body text-body-sm text-ink-secondary">
                            {lesson.core_idea}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => toggleUnderstood(lesson.lesson_id)}
                          className={`px-3 py-1 rounded-full font-label text-[12px] border shrink-0 transition-colors ${
                            done
                              ? "bg-status-success-bg border-status-success/35 text-status-success"
                              : "bg-surface border-border text-ink hover:border-sage"
                          }`}
                        >
                          {done ? "✓ Understood" : "Mark Understood"}
                        </button>
                      </div>

                      {/* Inside Lesson: 3-Tab Switcher (when 1-at-a-time) */}
                      {!showAllLessons && (
                        <div className="grid grid-cols-3 sm:inline-flex w-full sm:w-auto rounded-full bg-surface border border-border p-0.5 text-[12px]">
                          {(
                            [
                              { id: "eli5", label: "Explain Like I'm 5", shortLabel: "ELI5" },
                              { id: "deep", label: "Deep Dive", shortLabel: "Deep Dive" },
                              { id: "memory", label: "Memory & Proof", shortLabel: "Memory" },
                            ] as const
                          ).map((tab) => (
                            <button
                              key={tab.id}
                              type="button"
                              onClick={() => setLessonViewTab(tab.id)}
                              className={`px-2 sm:px-3 py-1.5 sm:py-1 rounded-full font-label text-center transition-colors ${
                                lessonViewTab === tab.id
                                  ? "bg-card text-ink border border-border shadow-editorial"
                                  : "text-ink-secondary hover:text-ink"
                              }`}
                            >
                              <span className="sm:hidden">{tab.shortLabel}</span>
                              <span className="hidden sm:inline">{tab.label}</span>
                            </button>
                          ))}
                        </div>
                      )}

                      {/* ELI5 + Real-World Example */}
                      {(showAllLessons || lessonViewTab === "eli5") && (
                        <div className="space-y-3">
                          <div className="rounded-md bg-sage-soft/75 border border-sage/20 p-4 space-y-1.5">
                            <span className="font-label text-[11px] uppercase tracking-[0.08em] text-sage">
                              Explain Like I&apos;m 5 · Simple Analogy
                            </span>
                            <p className="font-body text-body-md text-ink leading-relaxed">
                              {lesson.eli5_explanation}
                            </p>
                          </div>
                          <div className="rounded-md bg-surface border border-border p-3.5 space-y-1">
                            <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                              Real-World Example
                            </span>
                            <p className="font-body text-body-sm text-ink leading-relaxed">
                              {lesson.real_world_example}
                            </p>
                          </div>
                        </div>
                      )}

                      {/* Deep Dive + Step-by-Step + Watch Out */}
                      {(showAllLessons || lessonViewTab === "deep") && (
                        <div className="space-y-3">
                          <div className="space-y-1.5">
                            <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                              How &amp; Why It Works
                            </span>
                            <p className="font-body text-body-md text-ink leading-relaxed">
                              {lesson.deep_explanation}
                            </p>
                          </div>

                          {lesson.step_by_step.length > 0 && (
                            <div className="space-y-2">
                              <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                                Step by Step
                              </span>
                              <ol className="space-y-2">
                                {lesson.step_by_step.map((step, sIdx) => (
                                  <li
                                    key={sIdx}
                                    className="flex items-start gap-2.5 rounded-md bg-surface border border-border/80 px-3.5 py-2.5"
                                  >
                                    <span className="w-5 h-5 rounded-full bg-card border border-border font-mono text-[11px] text-sage flex items-center justify-center shrink-0 mt-0.5">
                                      {sIdx + 1}
                                    </span>
                                    <span className="font-body text-body-sm text-ink leading-relaxed">
                                      {step}
                                    </span>
                                  </li>
                                ))}
                              </ol>
                            </div>
                          )}

                          {lesson.watch_out && (
                            <div className="rounded-md bg-status-warning-bg/75 border border-status-warning/25 px-3.5 py-2.5 space-y-1">
                              <span className="font-label text-[11px] uppercase tracking-[0.08em] text-status-warning">
                                Exam Watch-Out
                              </span>
                              <p className="font-body text-body-sm text-ink leading-relaxed">
                                {lesson.watch_out}
                              </p>
                            </div>
                          )}
                        </div>
                      )}

                      {/* Memory Hook + Clickable Source Citations */}
                      {(showAllLessons || lessonViewTab === "memory") && (
                        <div className="space-y-3">
                          <div className="rounded-md bg-terracotta-soft/75 border border-terracotta/25 p-4 space-y-1.5">
                            <span className="font-label text-[11px] uppercase tracking-[0.08em] text-terracotta">
                              Memory Hook / Mnemonic
                            </span>
                            <p className="font-body text-body-md text-ink leading-relaxed">
                              {lesson.memory_hook}
                            </p>
                          </div>

                          {lesson.citations.length > 0 && (
                            <div className="space-y-1.5">
                              <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                                Verify in Your Readings
                              </span>
                              <div className="flex flex-col gap-1.5">
                                {lesson.citations.map((cit, cIdx) => (
                                  <button
                                    key={`${cit.doc_id}-${cit.start_char}-${cIdx}`}
                                    type="button"
                                    onClick={() =>
                                      onJumpToSource({
                                        doc_id: cit.doc_id,
                                        doc_title: cit.doc_title,
                                        start_char: cit.start_char,
                                        end_char: cit.end_char,
                                        quote: cit.source_quote,
                                        tone: "green",
                                      })
                                    }
                                    className="text-left rounded-md bg-surface hover:bg-sage-soft/60 border border-border hover:border-sage/35 px-3 py-2 transition-colors"
                                  >
                                    <span className="block font-label text-[11px] text-sage">
                                      {cit.doc_title} →
                                    </span>
                                    <span className="block font-body text-[12.5px] text-ink-secondary line-clamp-2">
                                      &ldquo;{cit.source_quote}&rdquo;
                                    </span>
                                  </button>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      )}

                      {/* Lesson Footer Controls */}
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-border">
                        {!showAllLessons ? (
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              disabled={activeLessonIdx === 0}
                              onClick={() => {
                                setActiveLessonIdx((i) => Math.max(0, i - 1));
                                setLessonViewTab("eli5");
                              }}
                              className="px-3 py-1 rounded-full bg-surface border border-border font-label text-[12px] text-ink disabled:opacity-40 hover:border-border-strong transition-colors"
                            >
                              ← Prev
                            </button>
                            <button
                              type="button"
                              disabled={activeLessonIdx >= lessons.length - 1}
                              onClick={() => {
                                setActiveLessonIdx((i) =>
                                  Math.min(lessons.length - 1, i + 1)
                                );
                                setLessonViewTab("eli5");
                              }}
                              className="px-3 py-1 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-[12px] disabled:opacity-40 transition-colors"
                            >
                              Next Lesson →
                            </button>
                          </div>
                        ) : (
                          <span />
                        )}

                        <button
                          type="button"
                          onClick={() => {
                            onChangeSubMode("eli5");
                            setConceptInput(lesson.title);
                            onExplainConcept(lesson.title);
                          }}
                          className="font-label text-[12px] text-sage hover:underline"
                        >
                          Go even deeper on this topic →
                        </button>
                      </div>
                    </article>
                  );
                }
              )}
            </div>
          )}
        </div>
      )}

      {/* === MODE 2: EXPLAIN LIKE I'M 5 (3-LEVEL CONCEPT STUDIO) === */}
      {subMode === "eli5" && (
        <div className="flex flex-col flex-1 gap-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (conceptInput.trim()) {
                onExplainConcept(conceptInput.trim());
              }
            }}
            className="flex items-center gap-2 bg-surface border border-border rounded-full pl-4 pr-1.5 py-1.5 focus-within:border-sage focus-within:ring-2 focus-within:ring-sage/15 transition-all"
          >
            <input
              type="text"
              value={conceptInput}
              onChange={(e) => setConceptInput(e.target.value)}
              disabled={!backendOnline}
              placeholder="Type any confusing concept or term..."
              className="flex-1 min-w-0 bg-transparent border-0 p-0 font-body text-[16px] sm:text-body-sm text-ink placeholder:text-ink-muted focus:ring-0 focus:outline-none disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!backendOnline || conceptLoading || conceptInput.trim().length < 2}
              className="px-3.5 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover disabled:opacity-40 font-label text-label-md shrink-0 active:scale-[0.98] transition-all"
            >
              Explain
            </button>
          </form>

          {conceptLoading ? (
            <div className="py-8 space-y-4 animate-fade-up">
              <div className="flex items-center gap-2 text-body-sm text-sage">
                <span className="w-2 h-2 rounded-full bg-sage animate-pulse" />
                <span>Translating this concept into simple analogies &amp; step-by-step notes...</span>
              </div>
              <div className="h-28 w-full rounded-lg verity-shimmer" />
              <div className="h-36 w-full rounded-lg verity-shimmer" />
            </div>
          ) : !conceptResult ? (
            <div className="my-auto flex flex-col items-center text-center px-6 py-8 space-y-5 animate-fade-up">
              <span className="px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
                ELI5 · Step-by-Step · Exam Precision
              </span>
              <div className="space-y-1.5 max-w-sm">
                <h3 className="font-editorial text-[30px] leading-tight text-ink">
                  Explain it like I&apos;m <em className="italic">five</em>.
                </h3>
                <p className="font-body text-body-sm text-ink-secondary leading-relaxed">
                  Enter any complicated concept from your module. You&apos;ll get an instant everyday analogy, a little-by-little breakdown, and exact exam-ready wording linked to your sources.
                </p>
              </div>
              {suggestedConcepts.length > 0 && backendOnline && (
                <div className="space-y-2 max-w-md">
                  <p className="font-label text-[11px] uppercase tracking-[0.06em] text-ink-muted">
                    Topics detected in your readings
                  </p>
                  <div className="flex flex-wrap items-center justify-center gap-2">
                    {suggestedConcepts.map((item) => (
                      <button
                        key={item}
                        type="button"
                        onClick={() => {
                          setConceptInput(item);
                          onExplainConcept(item);
                        }}
                        className="px-3 py-1.5 rounded-full bg-surface border border-border hover:border-sage hover:bg-sage-soft/60 font-label text-[12px] text-ink transition-colors"
                      >
                        {item}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <article className="rounded-lg bg-card border border-border shadow-editorial p-4 sm:p-5 space-y-4 animate-fade-up">
              <div className="space-y-1.5 pb-3 border-b border-border">
                <span className="font-label text-[11px] uppercase tracking-[0.08em] text-sage">
                  Concept Breakdown
                </span>
                <h3 className="font-editorial text-[24px] sm:text-[26px] leading-tight text-ink">
                  {conceptResult.concept}
                </h3>
                <p className="font-body text-body-sm text-ink-secondary">
                  {conceptResult.one_liner}
                </p>
              </div>

              {/* Instant 3-Level Depth Switcher */}
              <div className="grid grid-cols-3 sm:inline-flex w-full sm:w-auto rounded-full bg-surface border border-border p-0.5 text-[12px]">
                {(
                  [
                    { id: "eli5", label: "Explain Like I'm 5", shortLabel: "ELI5" },
                    { id: "steps", label: "Step-by-Step", shortLabel: "Steps" },
                    { id: "exam", label: "Exam-Ready", shortLabel: "Exam" },
                  ] as const
                ).map((lvl) => (
                  <button
                    key={lvl.id}
                    type="button"
                    onClick={() => setExplainDepth(lvl.id)}
                    className={`px-2 sm:px-3 py-1.5 sm:py-1 rounded-full font-label text-center transition-colors ${
                      explainDepth === lvl.id
                        ? "bg-card text-ink border border-border shadow-editorial"
                        : "text-ink-secondary hover:text-ink"
                    }`}
                  >
                    <span className="sm:hidden">{lvl.shortLabel}</span>
                    <span className="hidden sm:inline">{lvl.label}</span>
                  </button>
                ))}
              </div>

              {explainDepth === "eli5" && (
                <div className="rounded-md bg-sage-soft/80 border border-sage/25 p-4 space-y-1.5 animate-fade-up">
                  <span className="font-label text-[11px] uppercase tracking-[0.08em] text-sage">
                    Imagine It Like This (ELI5)
                  </span>
                  <p className="font-body text-body-md text-ink leading-relaxed">
                    {conceptResult.eli5_analogy}
                  </p>
                </div>
              )}

              {explainDepth === "steps" && (
                <div className="space-y-3 animate-fade-up">
                  <ol className="space-y-2">
                    {conceptResult.step_by_step.map((step, i) => (
                      <li
                        key={i}
                        className="flex items-start gap-2.5 rounded-md bg-surface border border-border/80 px-3.5 py-2.5"
                      >
                        <span className="w-5 h-5 rounded-full bg-card border border-border font-mono text-[11px] text-sage flex items-center justify-center shrink-0 mt-0.5">
                          {i + 1}
                        </span>
                        <span className="font-body text-body-sm text-ink leading-relaxed">
                          {step}
                        </span>
                      </li>
                    ))}
                  </ol>
                  <div className="rounded-md bg-surface/60 border border-border p-3.5 space-y-1">
                    <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                      Deeper Picture
                    </span>
                    <p className="font-body text-body-sm text-ink leading-relaxed">
                      {conceptResult.deep_dive}
                    </p>
                  </div>
                </div>
              )}

              {explainDepth === "exam" && (
                <div className="space-y-3 animate-fade-up">
                  <div className="rounded-md bg-surface border border-border p-4 space-y-1.5">
                    <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink">
                      Exam-Ready Precision
                    </span>
                    <p className="font-body text-body-md text-ink leading-relaxed">
                      {conceptResult.exam_precision}
                    </p>
                  </div>
                  <div className="rounded-md bg-status-warning-bg/75 border border-status-warning/25 p-3.5 space-y-1">
                    <span className="font-label text-[11px] uppercase tracking-[0.08em] text-status-warning">
                      Common Misconception
                    </span>
                    <p className="font-body text-body-sm text-ink leading-relaxed">
                      {conceptResult.common_misconception}
                    </p>
                  </div>
                </div>
              )}

              {/* Always-visible Memory Hook */}
              <div className="rounded-md bg-terracotta-soft/70 border border-terracotta/25 px-4 py-3 space-y-1">
                <span className="font-label text-[11px] uppercase tracking-[0.08em] text-terracotta">
                  Memory Hook
                </span>
                <p className="font-body text-body-sm text-ink leading-relaxed">
                  {conceptResult.memory_hook}
                </p>
              </div>

              {/* Exact Source Citations */}
              {conceptResult.citations.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                    Grounded in Your Readings
                  </span>
                  <div className="flex flex-col gap-1.5">
                    {conceptResult.citations.map((cit, i) => (
                      <button
                        key={`${cit.doc_id}-${cit.start_char}-${i}`}
                        type="button"
                        onClick={() =>
                          onJumpToSource({
                            doc_id: cit.doc_id,
                            doc_title: cit.doc_title,
                            start_char: cit.start_char,
                            end_char: cit.end_char,
                            quote: cit.source_quote,
                            tone: "blue",
                          })
                        }
                        className="text-left rounded-md bg-surface hover:bg-sage-soft/60 border border-border hover:border-sage/35 px-3 py-2 transition-colors"
                      >
                        <span className="block font-label text-[11px] text-sage">
                          {cit.doc_title} →
                        </span>
                        <span className="block font-body text-[12.5px] text-ink-secondary line-clamp-2">
                          &ldquo;{cit.source_quote}&rdquo;
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </article>
          )}
        </div>
      )}

      {/* === MODE 3: CLASSIC QUICK CRAM VERIFIED STUDY SHEET === */}
      {subMode === "cram" && (
        <div className="flex flex-col flex-1 gap-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              onGenerateReviewer();
            }}
            className="flex items-center gap-2 bg-surface border border-border rounded-full pl-4 pr-1.5 py-1.5 focus-within:border-sage focus-within:ring-2 focus-within:ring-sage/15 transition-all"
          >
            <input
              type="text"
              value={reviewerTopic}
              onChange={(e) => onChangeReviewerTopic(e.target.value)}
              disabled={!backendOnline}
              placeholder="Optional focus topic (blank = full summary)..."
              className="flex-1 min-w-0 bg-transparent border-0 p-0 font-body text-[16px] sm:text-body-sm text-ink placeholder:text-ink-muted focus:ring-0 focus:outline-none disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!backendOnline || reviewerLoading}
              className="px-3.5 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover disabled:opacity-40 font-label text-label-md shrink-0 active:scale-[0.98] transition-all"
            >
              {reviewerRun ? "Refresh" : "Generate"}
            </button>
          </form>

          {reviewerLoading ? (
            <div className="py-6 space-y-3 animate-fade-up">
              <div className="flex items-center gap-2 text-body-sm text-sage">
                <span className="w-2 h-2 rounded-full bg-sage animate-pulse" />
                <span>Composing your verified cram sheet...</span>
              </div>
              <div className="h-4 w-11/12 rounded-full verity-shimmer" />
              <div className="h-4 w-4/5 rounded-full verity-shimmer" />
              <div className="h-4 w-9/12 rounded-full verity-shimmer" />
            </div>
          ) : !reviewerRun ? (
            <div className="my-auto flex flex-col items-center text-center px-6 py-10 space-y-4 animate-fade-up">
              <span className="px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
                Printable Exam Summary
              </span>
              <div className="space-y-1.5 max-w-sm">
                <h3 className="font-editorial text-[30px] leading-tight text-ink">
                  Quick <em className="italic">cram sheet</em>.
                </h3>
                <p className="font-body text-body-sm text-ink-secondary">
                  Generate a condensed, claim-verified checklist across all readings and export to Markdown or Print/PDF.
                </p>
              </div>
              {backendOnline && (
                <button
                  type="button"
                  onClick={onGenerateReviewer}
                  className="px-5 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
                >
                  Generate Quick Cram Sheet
                </button>
              )}
            </div>
          ) : (
            <article className="flex flex-col gap-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2.5">
                <span className="font-title text-title-sm text-ink">
                  Exam Cram Sheet
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => exportStudySheetMarkdown(workspaceName, reviewerRun)}
                    className="px-2.5 py-1 rounded-full bg-surface border border-border font-label text-[11.5px] text-ink-secondary hover:text-ink hover:border-border-strong transition-colors"
                  >
                    Export .md
                  </button>
                  <button
                    type="button"
                    onClick={() => printStudySheetPdf(workspaceName, reviewerRun)}
                    className="px-2.5 py-1 rounded-full bg-surface border border-border font-label text-[11.5px] text-sage hover:bg-sage-soft transition-colors"
                  >
                    Print / PDF
                  </button>
                  <span className="font-label text-[11px] text-ink-muted uppercase tracking-[0.06em]">
                    {reviewerRun.claims.length} points
                  </span>
                </div>
              </div>

              <div className="flex flex-col gap-2 text-ink">
                {reviewerRun.claims.map((cv, idx) => {
                  const isSelected =
                    selectedClaim?.claim.claim_id === cv.claim.claim_id && !activeSpan;
                  const meta = VERDICT_META[cv.verdict];
                  return (
                    <div
                      key={cv.claim.claim_id}
                      style={{ animationDelay: `${idx * 35}ms` }}
                      onClick={() => onSelectClaim(cv)}
                      className={`cursor-pointer font-body text-body-md leading-relaxed text-pretty rounded-md px-3.5 py-2.5 -mx-2 transition-colors duration-state-change animate-fade-up ${
                        isSelected
                          ? meta.sentenceHighlightClass
                          : "hover:bg-surface/80"
                      }`}
                    >
                      <span>{cv.claim.text}</span>{" "}
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectClaim(cv);
                        }}
                        className="inline-flex align-middle ml-1 transition-transform duration-150 hover:scale-[1.03] active:scale-[0.97]"
                      >
                        <VerdictBadge verdict={cv.verdict} active={isSelected} />
                      </button>
                    </div>
                  );
                })}
              </div>
              <p className="font-body text-[12px] text-ink-muted pt-3 border-t border-border">
                Select any sentence to inspect the highlighted passage in your sources.
              </p>
            </article>
          )}
        </div>
      )}
    </div>
  );
}
