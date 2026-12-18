"use client";

import Link from "next/link";
import { useState } from "react";
import { VerityWordmark } from "./VerityWordmark";

interface Props {
  onStartStudying: () => void;
  onSignIn: () => void;
}

type PreviewMode = "ask" | "feynman" | "flashcard";

interface DemoClaim {
  id: number;
  text: string;
  badge: string;
  badgeCls: string;
  highlightCls: string;
  docTitle: string;
  section: string;
  before: string;
  quote: string;
  after: string;
  markCls: string;
  conflict?: {
    supportDoc: string;
    supportQuote: string;
    disagreeDoc: string;
    disagreeQuote: string;
  };
}

const DEMO_CLAIMS: DemoClaim[] = [
  {
    id: 0,
    text: "Pulling an all-nighter reduces hippocampal memory encoding by up to 40% the next day.",
    badge: "✓ Verified",
    badgeCls: "bg-status-success-bg text-status-success border-status-success/30",
    highlightCls: "bg-status-success-bg/55 border-l-2 border-status-success",
    docTitle: "Walker et al. (2023).pdf",
    section: "2.1 Hippocampal Encoding Deficit",
    before:
      "Across controlled fMRI recall trials, participants kept awake for 24 hours exhibited a sharp drop in medial temporal lobe activity. ",
    quote:
      "Sleep deprivation impairs hippocampal encoding by up to 40% the following day compared with rested controls.",
    after: " Subsequent retention scores remained suppressed even when attention was cued.",
    markCls: "bg-status-success-bg text-ink",
  },
  {
    id: 1,
    text: "Short 20-minute naps fully restore memory consolidation after total sleep loss.",
    badge: "⇄ Sources Disagree",
    badgeCls: "bg-status-info-bg text-status-info border-status-info/30",
    highlightCls: "bg-status-info-bg/55 border-l-2 border-status-info",
    docTitle: "Chen & Patel Study.pdf",
    section: "3.2 Nap Duration After Total Sleep Deprivation",
    before:
      "Participants assigned to the 24-hour wakefulness protocol completed a delayed word-pair recall battery after a scheduled recovery nap. ",
    quote:
      "Naps under 30 minutes showed no statistically significant recovery after full sleep deprivation (p = 0.42)",
    after: ", whereas 90-minute cycles restored slow-wave spindle density.",
    markCls: "bg-status-error-bg text-ink",
    conflict: {
      supportDoc: "Lecture 04 · Mild Fatigue",
      supportQuote:
        "Under mild overnight restriction (5–6h), brief 20-minute naps restored recall scores to baseline.",
      disagreeDoc: "Chen & Patel · 24h Protocol",
      disagreeQuote:
        "Naps under 30 minutes showed no statistically significant recovery after full sleep deprivation (p = 0.42).",
    },
  },
  {
    id: 2,
    text: "Caffeine completely reverses sleep-debt memory decline before an exam.",
    badge: "✕ Contradicts Source",
    badgeCls: "bg-status-error-bg text-status-error border-status-error/30",
    highlightCls: "bg-status-error-bg/55 border-l-2 border-status-error",
    docTitle: "Lab Notes Week 5.md",
    section: "Stimulants vs. Memory Consolidation",
    before: "Adenosine receptor antagonists elevate alertness temporarily during testing. However, ",
    quote:
      "caffeine only masks subjective drowsiness and does not reverse sleep-debt memory decline or hippocampal encoding deficits.",
    after: " Relying on coffee after an all-nighter leaves declarative recall impaired.",
    markCls: "bg-status-error-bg text-ink",
  },
];

const STUDY_TOOLS = [
  {
    num: "01",
    tag: "Any Course File",
    title: "Upload slides, PDFs, audio, video & YouTube",
    desc: "Drop PowerPoint decks (including speaker notes), PDFs, Word docs, whiteboard photos, lecture recordings, or YouTube links — structured cleanly without raw Markdown clutter.",
  },
  {
    num: "02",
    tag: "Ask Notes",
    title: "Multi-turn answers with exact proof highlights",
    desc: "Ask follow-ups or tap 1-click exam chips. Every sentence maps to its exact character offset in your Source Reader and flags when lecture slides contradict a textbook.",
  },
  {
    num: "03",
    tag: "Exam Prep",
    title: "Mock quizzes, Weak-Spot Drill & Feynman Mode",
    desc: "Generate 5, 10, or 15 conceptual exam questions, drill only what you missed until 100%, or teach a topic from memory and get a 0–100 recall grade.",
  },
  {
    num: "04",
    tag: "Retention",
    title: "3D SM-2 Spaced-Repetition Flashcards",
    desc: "Flip cards with Space, rate Again / Hard / Good / Easy (keys 1–4), shuffle to prevent order memorization, and export directly to Anki .csv.",
  },
  {
    num: "05",
    tag: "Writing Studio",
    title: "Honest style analyzer & natural voice polisher",
    desc: "No black-box AI-detector gimmicks — inspect real burstiness, lexical variety, and cliché spans, then rewrite drafts cleanly with Before → After scoring.",
  },
];

export function LandingPage({ onStartStudying, onSignIn }: Props) {
  const [previewMode, setPreviewMode] = useState<PreviewMode>("ask");
  const [activeClaimIdx, setActiveClaimIdx] = useState<number>(1);
  const [demoFlipped, setDemoFlipped] = useState<boolean>(false);

  const selectedClaim = DEMO_CLAIMS[activeClaimIdx] ?? DEMO_CLAIMS[1];

  return (
    <div className="min-h-[100dvh] bg-canvas text-ink flex flex-col overflow-x-hidden">
      {/* STICKY EDITORIAL TOP BAR */}
      <header className="sticky top-0 z-30 h-16 bg-canvas/90 backdrop-blur-md border-b border-border/80">
        <div className="max-w-6xl mx-auto h-full px-5 sm:px-8 flex items-center justify-between gap-4">
          <VerityWordmark size="md" />

          <nav
            aria-label="Landing navigation"
            className="hidden md:flex items-center gap-7 font-label text-label-md text-ink-secondary"
          >
            <a href="#preview" className="hover:text-ink transition-colors">
              Live Preview
            </a>
            <a href="#tools" className="hover:text-ink transition-colors">
              Study Tools
            </a>
            <a href="#proof" className="hover:text-ink transition-colors">
              Benchmarks
            </a>
            <Link href="/promo" className="hover:text-sage transition-colors">
              60s Film ↗
            </Link>
          </nav>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onSignIn}
              className="px-3.5 py-1.5 rounded-full font-label text-label-md text-ink-secondary hover:text-ink hover:bg-surface transition-colors"
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={onStartStudying}
              className="px-4 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
            >
              Start Studying
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* SECTION 1: EDITORIAL HERO + INTERACTIVE LIVE PREVIEW */}
        <section id="preview" className="max-w-6xl mx-auto px-5 sm:px-8 pt-14 sm:pt-20 pb-16">
          <div className="max-w-2xl mx-auto text-center space-y-5 animate-fade-up">
            <span className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-sage-soft border border-sage/20 text-sage font-label text-[11.5px] tracking-[0.06em] uppercase">
              <span className="w-1.5 h-1.5 rounded-full bg-sage" />
              Evidence-First Study Workspace
            </span>

            <h1 className="font-editorial text-[44px] sm:text-[62px] leading-[1.04] tracking-[-0.02em] text-ink text-balance">
              Study from your <em className="italic text-sage">actual</em> readings.
            </h1>

            <p className="font-body text-[15.5px] sm:text-[17px] leading-relaxed text-ink-secondary max-w-xl mx-auto text-pretty">
              Upload slides, PDFs, lecture recordings, or YouTube links. Every answer, exam quiz,
              and flashcard links to the exact proving line — and catches when two readings disagree
              before exam day.
            </p>

            <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
              <button
                type="button"
                onClick={onStartStudying}
                className="px-6 py-2.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-lg active:scale-[0.98] transition-all"
              >
                Start Studying Free →
              </button>
              <button
                type="button"
                onClick={onSignIn}
                className="px-5 py-2.5 rounded-full bg-card border border-border hover:border-border-strong font-label text-label-lg text-ink transition-colors"
              >
                Sign In with Google
              </button>
              <Link
                href="/promo"
                className="px-4 py-2.5 rounded-full font-label text-label-md text-sage hover:underline"
              >
                Watch 60s Film ↗
              </Link>
            </div>
          </div>

          {/* INTERACTIVE PRODUCT PREVIEW WINDOW */}
          <div
            className="mt-12 sm:mt-14 rounded-xl bg-surface border border-border shadow-editorial-md p-3 sm:p-4 animate-fade-up"
            style={{ animationDelay: "120ms" }}
          >
            {/* Preview Top Chrome */}
            <div className="flex flex-wrap items-center justify-between gap-3 px-2 pb-3 border-b border-border/80">
              <div className="flex items-center gap-2.5">
                <span className="flex items-center gap-1.5" aria-hidden="true">
                  <span className="w-2.5 h-2.5 rounded-full bg-border-strong" />
                  <span className="w-2.5 h-2.5 rounded-full bg-border-strong" />
                  <span className="w-2.5 h-2.5 rounded-full bg-border-strong" />
                </span>
                <span className="font-label text-[12px] text-ink-secondary">
                  BIO 201 · Sleep &amp; Memory Readings — Interactive Demo
                </span>
              </div>

              <div className="grid grid-cols-3 sm:inline-flex w-full sm:w-auto rounded-full bg-card border border-border p-0.5 text-[12px]">
                {(
                  [
                    { id: "ask", label: "Ask Notes", shortLabel: "Ask" },
                    { id: "feynman", label: "Feynman Grader", shortLabel: "Feynman" },
                    { id: "flashcard", label: "SM-2 Flashcard", shortLabel: "Flashcard" },
                  ] as const
                ).map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setPreviewMode(tab.id)}
                    className={`px-2.5 sm:px-3 py-1 rounded-full font-label text-center transition-colors ${
                      previewMode === tab.id
                        ? "bg-cta text-on-cta"
                        : "text-ink-secondary hover:text-ink"
                    }`}
                  >
                    <span className="sm:hidden">{tab.shortLabel}</span>
                    <span className="hidden sm:inline">{tab.label}</span>
                  </button>
                ))}
              </div>
            </div>

            {/* Interactive Preview Body */}
            {previewMode === "ask" ? (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 pt-3.5">
                {/* Left: Clickable Verified Claims */}
                <div className="lg:col-span-6 bg-card rounded-lg border border-border p-5 space-y-4">
                  <div className="flex justify-end">
                    <div className="bg-surface border border-border rounded-lg px-3.5 py-2 text-body-sm text-ink">
                      Does pulling an all-nighter hurt memory, and can a 20-minute nap or coffee fix it?
                    </div>
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-[11px] font-label uppercase tracking-[0.06em] text-ink-muted">
                      <span>Grounded Answer · Click any sentence</span>
                      <span>3 claims</span>
                    </div>

                    {DEMO_CLAIMS.map((c, idx) => {
                      const active = idx === activeClaimIdx;
                      return (
                        <button
                          key={c.id}
                          type="button"
                          onClick={() => setActiveClaimIdx(idx)}
                          className={`w-full text-left rounded-md px-3.5 py-2.5 transition-all duration-150 ${
                            active
                              ? c.highlightCls
                              : "hover:bg-surface/80 border-l-2 border-transparent"
                          }`}
                        >
                          <span className="font-body text-body-sm text-ink leading-relaxed">
                            {c.text}
                          </span>{" "}
                          <span
                            className={`inline-flex items-center px-2 py-0.5 ml-1 rounded-full border font-label text-[11px] align-middle ${c.badgeCls}`}
                          >
                            {c.badge}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Right: Live Synced Source Reader */}
                <div className="lg:col-span-6 bg-card rounded-lg border border-border overflow-hidden flex flex-col">
                  <div className="px-5 py-2.5 bg-surface border-b border-border flex items-center justify-between">
                    <span className="font-label text-label-md text-ink border-b-2 border-sage pb-0.5">
                      {selectedClaim.docTitle}
                    </span>
                    <span className="font-mono text-[11px] text-ink-muted">
                      Exact character offset
                    </span>
                  </div>

                  {selectedClaim.conflict && (
                    <div className="px-5 py-3.5 bg-surface/60 border-b border-border grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      <div className="rounded-md border border-status-success/25 bg-status-success-bg/75 p-2.5">
                        <span className="block font-label text-[10.5px] text-status-success">
                          Supports · {selectedClaim.conflict.supportDoc}
                        </span>
                        <p className="mt-1 font-body text-[12px] text-ink leading-snug">
                          &ldquo;{selectedClaim.conflict.supportQuote}&rdquo;
                        </p>
                      </div>
                      <div className="rounded-md border border-status-error/25 bg-status-error-bg/75 p-2.5">
                        <span className="block font-label text-[10.5px] text-status-error">
                          Disagrees · {selectedClaim.conflict.disagreeDoc}
                        </span>
                        <p className="mt-1 font-body text-[12px] text-ink leading-snug">
                          &ldquo;{selectedClaim.conflict.disagreeQuote}&rdquo;
                        </p>
                      </div>
                    </div>
                  )}

                  <div
                    key={selectedClaim.id}
                    className="p-5 space-y-2.5 flex-1 animate-fade-up"
                  >
                    <h3 className="font-title text-[15px] font-semibold text-ink">
                      {selectedClaim.section}
                    </h3>
                    <p className="font-body text-body-sm text-ink leading-[1.72]">
                      {selectedClaim.before}
                      <mark className={`${selectedClaim.markCls} px-1 py-0.5 rounded-sm`}>
                        {selectedClaim.quote}
                      </mark>
                      {selectedClaim.after}
                    </p>
                  </div>
                </div>
              </div>
            ) : previewMode === "feynman" ? (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 pt-3.5 animate-fade-up">
                <div className="lg:col-span-5 bg-card rounded-lg border border-border p-5 space-y-3">
                  <span className="inline-block px-2.5 py-0.5 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
                    Student Recall Attempt
                  </span>
                  <p className="font-label text-[12px] text-ink-muted">
                    Topic: Power naps &amp; caffeine after an all-nighter
                  </p>
                  <div className="rounded-md bg-surface border border-border p-3.5 font-body text-body-sm text-ink leading-relaxed">
                    &ldquo;Pulling an all-nighter hurts hippocampal memory encoding by 40% the next
                    day. Drinking caffeine completely fixes the memory decline, and a quick
                    20-minute nap always restores full memory.&rdquo;
                  </div>
                </div>
                <div className="lg:col-span-7 bg-card rounded-lg border border-border p-5 space-y-3">
                  <div className="flex items-baseline justify-between gap-2">
                    <div className="flex items-baseline gap-2">
                      <span className="font-editorial text-[36px] leading-none text-ink tabular-nums">
                        35
                      </span>
                      <span className="font-mono text-mono-sm text-ink-muted">/ 100</span>
                      <span className="px-2.5 py-0.5 rounded-full bg-status-error-bg text-status-error border border-status-error/25 font-label text-[11px]">
                        Needs Re-Study
                      </span>
                    </div>
                    <span className="font-mono text-[11px] text-ink-muted">
                      Source-verified feedback
                    </span>
                  </div>
                  <div className="rounded-md bg-status-success-bg/70 border border-status-success/25 p-3 text-[12.5px] text-ink">
                    <strong className="text-status-success">✓ Nailed:</strong> Recalled the 40%
                    hippocampal encoding drop accurately.
                  </div>
                  <div className="rounded-md bg-status-error-bg/75 border border-status-error/25 p-3 text-[12.5px] text-ink space-y-1">
                    <p>
                      <strong className="text-status-error">✕ Inaccuracy caught:</strong> Caffeine
                      only masks drowsiness — it does not reverse memory decline.
                    </p>
                    <p>
                      <strong className="text-status-error">✕ Missing boundary:</strong> 20-min naps
                      only work for mild fatigue (5–6h); full deprivation requires 90-min cycles.
                    </p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="pt-4 pb-2 flex flex-col items-center gap-4 animate-fade-up">
                <div className="flip-scene w-full max-w-lg">
                  <div
                    role="button"
                    tabIndex={0}
                    onClick={() => setDemoFlipped((f) => !f)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.code === "Space") {
                        e.preventDefault();
                        setDemoFlipped((f) => !f);
                      }
                    }}
                    className={`flip-card cursor-pointer w-full min-h-[210px] ${
                      demoFlipped ? "flip-card-flipped" : ""
                    }`}
                  >
                    <div className="flip-face absolute inset-0 rounded-lg border border-border bg-card p-6 shadow-editorial flex flex-col justify-between">
                      <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                        Active Recall Prompt · Click to Flip
                      </span>
                      <p className="font-title text-title-md text-ink text-center leading-relaxed my-auto">
                        Why do Lecture 04 and Chen &amp; Patel disagree on 20-minute naps?
                      </p>
                      <span className="text-center font-body text-[12px] text-sage">
                        Tap card to reveal source-locked answer ↻
                      </span>
                    </div>
                    <div className="flip-face flip-back absolute inset-0 rounded-lg border border-sage/35 bg-sage-soft p-6 shadow-editorial flex flex-col justify-between">
                      <span className="font-label text-[11px] uppercase tracking-[0.08em] text-sage">
                        Verified Answer · Lecture 04 &amp; Chen &amp; Patel
                      </span>
                      <p className="font-body text-body-md text-ink text-center leading-relaxed my-auto">
                        20-minute naps restore recall only after mild restriction (5–6h sleep).
                        After a full 24h all-nighter, naps under 30 min show no significant
                        recovery (p = 0.42); a 90-minute cycle is needed.
                      </p>
                      <span className="text-center font-mono text-[11px] text-sage">
                        SM-2 Rating: Again (10m) · Hard (1d) · Good (6d) · Easy (4d)
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </section>

        {/* SECTION 2: 5 CORE STUDY WEAPONS BENTO GRID */}
        <section id="tools" className="max-w-6xl mx-auto px-5 sm:px-8 py-16 border-t border-border/80">
          <div className="max-w-xl space-y-2 mb-10">
            <span className="font-label text-[11.5px] uppercase tracking-[0.08em] text-sage">
              Built for Exam Week
            </span>
            <h2 className="font-editorial text-[34px] sm:text-[42px] leading-[1.1] text-ink">
              Everything you need to master a class — in one <em className="italic">calm</em> place.
            </h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-6 gap-4">
            {STUDY_TOOLS.map((tool, i) => (
              <div
                key={tool.num}
                className={`bg-card rounded-lg border border-border p-6 flex flex-col justify-between gap-4 hover:border-border-strong transition-colors ${
                  i < 2 ? "md:col-span-3" : "md:col-span-2"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[12px] text-sage font-medium">{tool.num}</span>
                  <span className="px-2.5 py-0.5 rounded-full bg-surface border border-border font-label text-[11px] text-ink-secondary">
                    {tool.tag}
                  </span>
                </div>
                <div className="space-y-1.5">
                  <h3 className="font-title text-[16.5px] font-semibold text-ink leading-snug">
                    {tool.title}
                  </h3>
                  <p className="font-body text-body-sm text-ink-secondary leading-relaxed">
                    {tool.desc}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* SECTION 3: MEASURED PROOF + ZEIN KHALID CREATOR CARD */}
        <section id="proof" className="max-w-6xl mx-auto px-5 sm:px-8 py-16 border-t border-border/80">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
            {/* Benchmarks Card */}
            <div className="lg:col-span-7 bg-card rounded-xl border border-border p-7 sm:p-8 flex flex-col justify-between gap-6">
              <div className="space-y-2">
                <span className="font-label text-[11.5px] uppercase tracking-[0.08em] text-sage">
                  Verified Engineering, Not Marketing Claims
                </span>
                <h2 className="font-editorial text-[32px] leading-tight text-ink">
                  Built to catch hallucinations — <em className="italic">and prove it.</em>
                </h2>
                <p className="font-body text-body-sm text-ink-secondary leading-relaxed max-w-lg">
                  Evaluated across 45 hand-labeled adversarial claims comparing naive RAG against
                  VERITY&apos;s dual support/counter retrieval, deterministic numeric &amp; scope
                  gates, and exact character-offset provenance.
                </p>
              </div>

              <div className="grid grid-cols-3 gap-3 pt-2">
                <div className="rounded-lg bg-surface border border-border p-4">
                  <p className="font-editorial text-[30px] sm:text-[34px] leading-none text-ink tabular-nums">
                    +19.1
                  </p>
                  <p className="mt-1.5 font-label text-[11.5px] text-ink-secondary">
                    Macro-F1 over Naive RAG
                  </p>
                </div>
                <div className="rounded-lg bg-surface border border-border p-4">
                  <p className="font-editorial text-[30px] sm:text-[34px] leading-none text-sage tabular-nums">
                    0.0%
                  </p>
                  <p className="mt-1.5 font-label text-[11.5px] text-ink-secondary">
                    Hallucination Leak Rate
                  </p>
                </div>
                <div className="rounded-lg bg-surface border border-border p-4">
                  <p className="font-editorial text-[30px] sm:text-[34px] leading-none text-ink tabular-nums">
                    100%
                  </p>
                  <p className="mt-1.5 font-label text-[11.5px] text-ink-secondary">
                    Exact Offset Provenance
                  </p>
                </div>
              </div>
            </div>

            {/* Alpine Visual + Zein Khalid Creator Note */}
            <div className="lg:col-span-5 bg-card rounded-xl border border-border overflow-hidden flex flex-col">
              <div className="h-44 w-full overflow-hidden bg-surface">
                <img
                  src="/email-hero.jpg"
                  alt="Serene misty alpine mountains at dawn"
                  className="w-full h-full object-cover"
                />
              </div>
              <div className="p-6 flex-1 flex flex-col justify-between gap-4">
                <div className="space-y-2">
                  <span className="font-label text-[11px] uppercase tracking-[0.08em] text-sage">
                    Personal Project · Open to Feedback
                  </span>
                  <p className="font-body text-body-sm text-ink-secondary leading-relaxed">
                    Built by <strong className="text-ink font-medium">Zein Khalid</strong> as an
                    independent study intelligence project. Because AI can still make mistakes,
                    every output stays transparent and inspectable — and constructive criticism is
                    always welcome.
                  </p>
                </div>
                <div className="flex items-center justify-between pt-2 border-t border-border">
                  <Link
                    href="/promo"
                    className="font-label text-label-md text-sage hover:underline"
                  >
                    Watch the 60s Motion Film →
                  </Link>
                  <span className="font-mono text-[11px] text-ink-muted">Free forever</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* SECTION 4: FINAL CALM CTA */}
        <section className="max-w-4xl mx-auto px-5 sm:px-8 pt-6 pb-20 text-center">
          <div className="bg-surface rounded-xl border border-border px-6 py-12 space-y-5">
            <h2 className="font-editorial text-[36px] sm:text-[44px] leading-tight text-ink">
              Ready for your next <em className="italic text-sage">exam</em>?
            </h2>
            <p className="font-body text-body-md text-ink-secondary max-w-md mx-auto">
              Create a free workspace in seconds — your classes, notes, quizzes, and flashcards stay
              privately saved in the cloud.
            </p>
            <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
              <button
                type="button"
                onClick={onStartStudying}
                className="px-6 py-2.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-lg active:scale-[0.98] transition-all"
              >
                Create Free Account →
              </button>
              <button
                type="button"
                onClick={onSignIn}
                className="px-5 py-2.5 rounded-full bg-card border border-border hover:border-border-strong font-label text-label-lg text-ink transition-colors"
              >
                Sign In
              </button>
            </div>
          </div>
        </section>
      </main>

      {/* QUIET EDITORIAL FOOTER */}
      <footer className="border-t border-border py-6 px-5 sm:px-8">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3 text-[12px] text-ink-muted">
          <div className="flex items-center gap-2.5">
            <VerityWordmark size="sm" />
            <span>·</span>
            <span>Built by Zein Khalid</span>
          </div>
          <div className="flex items-center gap-5 font-label">
            <Link href="/promo" className="hover:text-ink transition-colors">
              60s Promo Film
            </Link>
            <button type="button" onClick={onSignIn} className="hover:text-ink transition-colors">
              Sign In
            </button>
            <button
              type="button"
              onClick={onStartStudying}
              className="hover:text-ink transition-colors"
            >
              Get Started
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
}
