"use client";

import React from "react";

export type PromoAspect = "16:9" | "9:16";

export const PROMO_DURATION = 60.0;

export const PROMO_SCENES = [
  { id: "hook", label: "01 · Problem", start: 0.0, end: 6.0 },
  { id: "brand", label: "02 · verity", start: 6.0, end: 11.5 },
  { id: "ingest", label: "03 · Live Import", start: 11.5, end: 20.0 },
  { id: "conflict", label: "04 · Ask & Proof", start: 20.0, end: 31.0 },
  { id: "quizfc", label: "05 · Quiz & Cards", start: 31.0, end: 40.0 },
  { id: "sheetwrite", label: "06 · Sheet & Write", start: 40.0, end: 48.0 },
  { id: "proof", label: "07 · Benchmarks", start: 48.0, end: 54.5 },
  { id: "finale", label: "08 · Finale", start: 54.5, end: 60.0 },
] as const;

function clamp01(x: number): number {
  return Math.max(0, Math.min(1, x));
}

function prog(t: number, start: number, duration: number): number {
  return clamp01((t - start) / duration);
}

function easeOutExpo(x: number): number {
  const c = clamp01(x);
  return c === 1 ? 1 : 1 - Math.pow(2, -10 * c);
}

function easeOutCubic(x: number): number {
  const c = clamp01(x);
  return 1 - Math.pow(1 - c, 3);
}

function easeOutBack(x: number): number {
  const c = clamp01(x);
  const c1 = 1.5;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
}

function sceneOpacity(
  t: number,
  start: number,
  end: number,
  fadeIn = 0.4,
  fadeOut = 0.4
): number {
  if (t < start - 0.05 || t > end + 0.05) return 0;
  const enter = fadeIn > 0 ? easeOutCubic(prog(t, start, fadeIn)) : 1;
  const exit = fadeOut > 0 ? 1 - easeOutCubic(prog(t, end - fadeOut, fadeOut)) : 1;
  return clamp01(Math.min(enter, exit));
}

interface Props {
  time: number;
  aspect: PromoAspect;
  stageRef?: React.RefObject<HTMLDivElement | null>;
  fullBleed?: boolean;
}

const DEMO_QUESTION =
  "Does a 20-minute nap fully restore memory after pulling an all-nighter?";

export function PromoStage({
  time: t,
  aspect,
  stageRef,
  fullBleed = false,
}: Props) {
  const isVertical = aspect === "9:16";
  const darkStage = t < 3.85 || (t >= 48.0 && t < 54.45);

  // =========================================================================
  // ACT 1 (0.0 -> 6.0s): THE PROBLEM & KINETIC HOOK
  // =========================================================================
  const a1Op = sceneOpacity(t, 0.0, 6.0, 0.15, 0.4);
  const a1Dark = t < 3.85;
  const a1Lines = [
    { text: "100-page PDFs.", p: easeOutExpo(prog(t, 0.25, 0.7)) },
    { text: "Conflicting slides.", p: easeOutExpo(prog(t, 1.1, 0.7)) },
    { text: "Two-hour lectures.", p: easeOutExpo(prog(t, 1.95, 0.7)) },
    { text: "AI that guesses.", p: easeOutExpo(prog(t, 2.8, 0.7)), accent: true },
  ];
  const a1Pivot = easeOutExpo(prog(t, 3.88, 0.95));

  // =========================================================================
  // ACT 2 (6.0 -> 11.5s): HANDWRITTEN VERITY BRAND REVEAL
  // =========================================================================
  const a2Op = sceneOpacity(t, 6.0, 11.5, 0.35, 0.45);
  const a2Ink = easeOutCubic(prog(t, 6.25, 1.35));
  const a2Stroke = easeOutCubic(prog(t, 6.75, 1.25));
  const a2Dot = easeOutBack(prog(t, 7.75, 0.5));
  const a2Sub = easeOutExpo(prog(t, 8.1, 0.95));
  const a2Pills = easeOutExpo(prog(t, 8.85, 0.9));
  const a2Scale = 1.1 - 0.1 * easeOutCubic(prog(t, 6.0, 4.2));

  // =========================================================================
  // ACT 3 (11.5 -> 20.0s): FULL WORKSPACE REVEAL + MULTIMODAL INGESTION DEMO
  // =========================================================================
  const a3Op = sceneOpacity(t, 11.5, 20.0, 0.4, 0.45);
  const a3Frame = easeOutExpo(prog(t, 11.6, 1.0));
  const a3Sources = [
    {
      badge: "PPT",
      title: "Lecture 04 – Sleep Cycles.pptx",
      meta: "18 slides · Speaker notes",
      isMedia: false,
      p: easeOutExpo(prog(t, 12.95, 0.75)),
    },
    {
      badge: "PDF",
      title: "Chen & Patel Study (2024).pdf",
      meta: "14 pages · Exact offsets",
      isMedia: false,
      p: easeOutExpo(prog(t, 13.75, 0.75)),
    },
    {
      badge: "YT",
      title: "Stanford Sleep Neuroscience",
      meta: "42:18 · Timestamped transcript",
      isMedia: true,
      p: easeOutExpo(prog(t, 14.55, 0.75)),
    },
    {
      badge: "AUDIO",
      title: "Prof. Seminar Recording.m4a",
      meta: "Auto-transcribed · Indexed",
      isMedia: true,
      p: easeOutExpo(prog(t, 15.35, 0.75)),
    },
  ];
  const a3Reader = easeOutExpo(prog(t, 16.3, 0.95));
  const a3Count = a3Sources.filter((s) => s.p > 0.35).length;

  // =========================================================================
  // ACT 4 (20.0 -> 31.0s): LIVE ASK NOTES + CONTRADICTION & SCOPE DRIFT CATCH
  // =========================================================================
  const a4Op = sceneOpacity(t, 20.0, 31.0, 0.4, 0.45);
  const a4TypedChars = Math.floor(
    DEMO_QUESTION.length * clamp01(prog(t, 20.3, 2.35))
  );
  const a4Typed = DEMO_QUESTION.slice(0, a4TypedChars);
  const a4Sent = t >= 22.8;
  const a4Zoom = 0.96 + 0.04 * easeOutCubic(prog(t, 22.8, 3.0));
  const a4Claim1 = easeOutExpo(prog(t, 23.3, 0.75));
  const a4Claim2 = easeOutExpo(prog(t, 24.3, 0.75));
  const a4DisputePill = easeOutBack(prog(t, 24.95, 0.55));
  const a4Claim3 = easeOutExpo(prog(t, 25.55, 0.75));
  const a4ProofA = easeOutExpo(prog(t, 26.0, 0.75));
  const a4ProofB = easeOutExpo(prog(t, 26.45, 0.75));
  const a4HlSweep = easeOutCubic(prog(t, 27.2, 1.35));
  const a4Saved = easeOutBack(prog(t, 28.9, 0.5));

  // =========================================================================
  // ACT 5 (31.0 -> 40.0s): PRACTICE QUIZ + 3D FLASHCARDS + ANKI EXPORT DEMO
  // =========================================================================
  const a5Op = sceneOpacity(t, 31.0, 40.0, 0.4, 0.45);
  const a5IsFlashcard = t >= 35.5;
  const a5TabSlide = easeOutCubic(prog(t, 35.3, 0.55)); // 0 -> Quiz, 1 -> Flashcards
  const a5QuizIn = sceneOpacity(t, 31.0, 35.65, 0.35, 0.35);
  const a5QuizPick = easeOutCubic(prog(t, 32.95, 0.55));
  const a5QuizExplain = easeOutExpo(prog(t, 33.4, 0.7));
  const a5FcIn = sceneOpacity(t, 35.4, 40.0, 0.35, 0.4);
  const a5FlipDeg = 180 * easeOutCubic(prog(t, 36.75, 1.05));
  const a5Mastered = easeOutCubic(prog(t, 38.05, 0.6));
  const a5AnkiPulse = easeOutBack(prog(t, 38.65, 0.5));

  // =========================================================================
  // ACT 6 (40.0 -> 48.0s): EXAM STUDY SHEET + PDF EXPORT & WRITING STUDIO
  // =========================================================================
  const a6Op = sceneOpacity(t, 40.0, 48.0, 0.4, 0.45);
  const a6Sheet = easeOutExpo(prog(t, 40.25, 0.85));
  const a6PdfBtn = easeOutBack(prog(t, 41.4, 0.55));
  const a6Write = easeOutExpo(prog(t, 42.3, 0.85));
  const a6PolishMix = easeOutCubic(prog(t, 44.1, 1.65));
  const a6Score = Math.round(42 + 52 * a6PolishMix);

  // =========================================================================
  // ACT 7 (48.0 -> 54.5s): REAL LOCAL NEURAL ABLATION PROOF
  // =========================================================================
  const a7Op = sceneOpacity(t, 48.0, 54.5, 0.35, 0.45);
  const a7Head = easeOutExpo(prog(t, 48.2, 0.75));
  const a7M1 = easeOutExpo(prog(t, 48.65, 0.75));
  const a7M2 = easeOutExpo(prog(t, 49.2, 0.75));
  const a7M3 = easeOutExpo(prog(t, 49.75, 0.75));
  const a7M4 = easeOutExpo(prog(t, 50.3, 0.75));
  const a7BarVerity = easeOutCubic(prog(t, 50.8, 1.1));
  const a7BarNaive = easeOutCubic(prog(t, 50.8, 1.1));

  // =========================================================================
  // ACT 8 (54.5 -> 60.0s): APPLE KEYNOTE FINALE
  // =========================================================================
  const a8Op = sceneOpacity(t, 54.5, 60.0, 0.45, 0.0);
  const a8Ink = easeOutCubic(prog(t, 54.85, 1.25));
  const a8Stroke = easeOutCubic(prog(t, 55.35, 1.15));
  const a8Dot = easeOutBack(prog(t, 56.3, 0.5));
  const a8Tag = easeOutExpo(prog(t, 56.65, 0.95));
  const a8Url = easeOutExpo(prog(t, 57.45, 0.9));

  return (
    <div
      ref={stageRef}
      className={`relative overflow-hidden select-none transition-colors duration-300 ${
        fullBleed
          ? "w-screen h-screen"
          : isVertical
          ? "w-full max-w-[390px] aspect-[9/16] rounded-[24px] border border-border shadow-editorial-md"
          : "w-full max-w-[1060px] aspect-[16/9] rounded-[20px] border border-border shadow-editorial-md"
      }`}
      style={{
        backgroundColor: darkStage ? "#1E221A" : "#FAF9F6",
      }}
    >
      {/* Subtle architectural paper light */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background: darkStage
            ? "radial-gradient(circle at 50% 40%, rgba(132,165,140,0.16), transparent 65%)"
            : "radial-gradient(circle at 50% 12%, rgba(232,237,233,0.75), transparent 60%)",
        }}
      />

      {/* =====================================================================
          ACT 1 (0.0s – 6.0s): THE PROBLEM & KINETIC HOOK
         ===================================================================== */}
      {a1Op > 0 && (
        <div
          style={{ opacity: a1Op }}
          className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center"
        >
          {a1Dark ? (
            <div className="space-y-2.5 sm:space-y-3.5">
              {a1Lines.map((line, i) => (
                <p
                  key={i}
                  style={{
                    opacity: line.p,
                    transform: `translate3d(0, ${(1 - line.p) * 30}px, 0) scale(${
                      0.96 + 0.04 * line.p
                    })`,
                  }}
                  className={`font-display font-semibold tracking-[-0.035em] ${
                    line.accent ? "text-[#D4896A]" : "text-[#FAF9F6]"
                  } ${
                    isVertical
                      ? "text-[31px] leading-[1.1]"
                      : "text-[44px] sm:text-[58px] leading-[1.06]"
                  }`}
                >
                  {line.text}
                </p>
              ))}
            </div>
          ) : (
            <div
              style={{
                opacity: a1Pivot,
                transform: `translate3d(0, ${(1 - a1Pivot) * 24}px, 0) scale(${
                  0.95 + 0.05 * a1Pivot
                })`,
              }}
              className="space-y-3 max-w-3xl"
            >
              <span className="inline-block px-3.5 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.11em]">
                Built for how you actually study
              </span>
              <h2
                className={`font-display font-semibold tracking-[-0.035em] text-ink ${
                  isVertical
                    ? "text-[34px] leading-[1.12]"
                    : "text-[52px] sm:text-[68px] leading-[1.04]"
                }`}
              >
                What if your study AI showed{" "}
                <span className="font-editorial italic font-normal text-sage">
                  exact proof?
                </span>
              </h2>
            </div>
          )}
        </div>
      )}

      {/* =====================================================================
          ACT 2 (6.0s – 11.5s): HANDWRITTEN VERITY BRAND REVEAL
         ===================================================================== */}
      {a2Op > 0 && (
        <div
          style={{
            opacity: a2Op,
            transform: `scale(${a2Scale})`,
          }}
          className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center"
        >
          <div className="flex flex-col items-center">
            <div
              style={{
                clipPath: `inset(0 ${(1 - a2Ink) * 100}% 0 0)`,
                transform: `translate3d(0, ${(1 - a2Ink) * 8}px, 0)`,
              }}
              className="inline-flex items-baseline leading-none text-ink"
            >
              <span
                className={`font-editorial italic font-normal tracking-[-0.02em] pr-[1px] ${
                  isVertical ? "text-[82px]" : "text-[116px] sm:text-[134px]"
                }`}
              >
                ve
              </span>
              <span
                className={`font-display font-semibold tracking-[-0.045em] ${
                  isVertical ? "text-[64px]" : "text-[90px] sm:text-[106px]"
                }`}
              >
                rity
              </span>
            </div>

            <svg
              viewBox="0 0 240 24"
              fill="none"
              aria-hidden="true"
              className={`${
                isVertical ? "w-[195px]" : "w-[290px] sm:w-[330px]"
              } h-6 -mt-2 overflow-visible`}
            >
              <path
                d="M 8 16 C 56 21, 120 3, 176 13 C 202 17, 218 13, 232 8"
                stroke="#4A5D4E"
                strokeWidth="2.1"
                strokeLinecap="round"
                strokeDasharray="260"
                strokeDashoffset={260 * (1 - a2Stroke)}
              />
              <circle
                cx="233"
                cy="7.5"
                r="2.8"
                fill="#B86B4B"
                style={{
                  opacity: clamp01(a2Dot),
                  transformBox: "fill-box",
                  transformOrigin: "center",
                  transform: `scale(${Math.max(0.01, a2Dot)})`,
                }}
              />
            </svg>
          </div>

          <p
            style={{
              opacity: a2Sub,
              transform: `translate3d(0, ${(1 - a2Sub) * 16}px, 0)`,
            }}
            className={`mt-5 font-body text-ink-secondary max-w-lg ${
              isVertical ? "text-[14px]" : "text-[18px] sm:text-[20px]"
            }`}
          >
            An editorial study &amp; writing workspace grounded in exact character-offset provenance.
          </p>

          <div
            style={{
              opacity: a2Pills,
              transform: `translate3d(0, ${(1 - a2Pills) * 12}px, 0)`,
            }}
            className="mt-5 flex flex-wrap items-center justify-center gap-2"
          >
            {["Ask Notes", "Practice Quiz", "3D Flashcards", "Study Sheet", "Writing Studio"].map(
              (tag) => (
                <span
                  key={tag}
                  className="px-3 py-1 rounded-full bg-surface border border-border font-label text-[11.5px] text-ink-secondary"
                >
                  {tag}
                </span>
              )
            )}
          </div>
        </div>
      )}

      {/* =====================================================================
          ACT 3 (11.5s – 20.0s): FULL 3-COLUMN WORKSPACE + MULTIMODAL IMPORT
         ===================================================================== */}
      {a3Op > 0 && (
        <div
          style={{ opacity: a3Op }}
          className="absolute inset-0 flex flex-col items-center justify-center p-4 sm:p-8 gap-3"
        >
          <div className="w-full max-w-[1040px] flex items-center justify-between px-1">
            <div>
              <span className="font-label text-[10.5px] uppercase tracking-[0.1em] text-sage">
                Step 01 · Drop Any Course Material
              </span>
              <h3
                className={`font-display font-semibold tracking-[-0.025em] text-ink ${
                  isVertical ? "text-[20px]" : "text-[26px]"
                }`}
              >
                Slides, PDFs, audio,{" "}
                <span className="font-editorial italic font-normal text-sage">
                  and YouTube lectures.
                </span>
              </h3>
            </div>
            <span className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-sage-soft text-sage font-mono text-[11px]">
              <span className="w-1.5 h-1.5 rounded-full bg-sage" />
              {a3Count} / 4 indexed
            </span>
          </div>

          {/* Live Editorial App Shell Frame */}
          <div
            style={{
              opacity: a3Frame,
              transform: `translate3d(0, ${(1 - a3Frame) * 26}px, 0) scale(${
                0.96 + 0.04 * a3Frame
              })`,
            }}
            className="w-full max-w-[1040px] flex-1 max-h-[540px] bg-canvas rounded-[16px] border border-border shadow-editorial-md overflow-hidden flex flex-col"
          >
            {/* App Top Bar */}
            <div className="h-11 px-4 border-b border-border bg-canvas flex items-center justify-between shrink-0">
              <div className="flex items-center gap-2.5">
                <span className="inline-flex items-baseline leading-none text-ink">
                  <span className="font-editorial italic text-[20px]">ve</span>
                  <span className="font-display font-semibold text-[15px] tracking-[-0.045em]">
                    rity
                  </span>
                </span>
                <span className="h-3.5 w-px bg-border" />
                <span className="font-body text-[12px] text-ink-secondary">
                  BIO 201 · Sleep &amp; Memory
                </span>
              </div>
              <div className="hidden sm:flex items-center gap-1 p-0.5 rounded-full bg-surface border border-border font-label text-[11px]">
                <span className="px-2.5 py-0.5 rounded-full bg-card border border-border text-ink">
                  Ask Notes
                </span>
                <span className="px-2.5 py-0.5 text-ink-muted">Practice Quiz</span>
                <span className="px-2.5 py-0.5 text-ink-muted">Flashcards</span>
                <span className="px-2.5 py-0.5 text-ink-muted">Study Sheet</span>
                <span className="px-2.5 py-0.5 text-ink-muted">Writing</span>
              </div>
              <span className="w-6 h-6 rounded-full bg-sage-soft border border-sage/20 text-sage font-label text-[11px] flex items-center justify-center">
                Z
              </span>
            </div>

            {/* App Body */}
            <div
              className={`flex-1 min-h-0 p-3.5 grid gap-3.5 ${
                isVertical ? "grid-cols-1" : "grid-cols-[310px_1fr]"
              }`}
            >
              {/* Soft Linen Sidebar with Animated Drop-in Sources */}
              <div className="bg-surface rounded-lg border border-border p-3 flex flex-col gap-2.5 overflow-hidden">
                <div className="flex items-center justify-between px-1">
                  <span className="font-label text-[10.5px] uppercase tracking-[0.08em] text-ink-muted">
                    Sources · {a3Count}
                  </span>
                  <span className="font-label text-[11px] text-sage">
                    + Link · + Paste · + File
                  </span>
                </div>

                <div className="space-y-2">
                  {a3Sources.map((src) => (
                    <div
                      key={src.title}
                      style={{
                        opacity: src.p,
                        transform: `translate3d(${(1 - src.p) * -28}px, 0, 0)`,
                      }}
                      className="bg-card rounded-md border border-border px-2.5 py-2 flex items-center gap-2.5"
                    >
                      <span
                        className={`px-1.5 h-6 min-w-[38px] rounded-sm border font-mono text-[9.5px] font-semibold flex items-center justify-center shrink-0 ${
                          src.isMedia
                            ? "bg-terracotta-soft border-terracotta/25 text-terracotta"
                            : "bg-surface border-border text-sage"
                        }`}
                      >
                        {src.badge}
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="font-label text-[12px] text-ink truncate">
                          {src.title}
                        </p>
                        <p className="font-mono text-[10px] text-ink-muted truncate">
                          {src.meta}
                        </p>
                      </div>
                      <span className="text-[11px] text-status-success font-label">✓</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Right Live Transcript / Slide Preview */}
              {!isVertical && (
                <div
                  style={{
                    opacity: a3Reader,
                    transform: `translate3d(0, ${(1 - a3Reader) * 14}px, 0)`,
                  }}
                  className="bg-card rounded-lg border border-border flex flex-col overflow-hidden"
                >
                  <div className="px-4 py-2 bg-surface border-b border-border flex items-center justify-between">
                    <div className="flex items-center gap-4 font-label text-[11.5px]">
                      <span className="text-ink border-b-2 border-sage pb-1 -mb-2">
                        Lecture 04 – Sleep Cycles.pptx
                      </span>
                      <span className="text-ink-muted">Stanford Sleep Neuroscience</span>
                    </div>
                    <span className="font-mono text-[10.5px] text-sage">
                      Exact Offsets Locked
                    </span>
                  </div>
                  <div className="p-5 space-y-3 font-body text-[13px] text-ink-secondary leading-[1.7]">
                    <p className="font-title text-[14px] text-ink">
                      ## Slide 6 — Power Naps &amp; Mild Fatigue
                    </p>
                    <p>
                      When students experience mild overnight restriction (5–6 hours of sleep),{" "}
                      <span className="bg-sage-soft text-ink px-1 py-0.5 rounded-sm">
                        brief 20-minute naps restored recall scores to baseline in lab tests.
                      </span>
                    </p>
                    <p className="text-[12px] text-ink-muted border-t border-border pt-2.5">
                      Speaker Notes: Contrast this with Chen &amp; Patel (2024) on 24-hour total sleep deprivation.
                    </p>
                    <div className="rounded-md bg-surface border border-border p-3 space-y-1">
                      <span className="font-mono text-[10px] text-terracotta uppercase tracking-wider">
                        Auto-Transcribed · Stanford Sleep Neuroscience
                      </span>
                      <p className="font-body text-[12px] text-ink">
                        [14:22] Sleep deprivation impairs hippocampal encoding by up to 40% the next day, reducing declarative memory retention.
                      </p>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          ACT 4 (20.0s – 31.0s): ASK NOTES + LIVE CONTRADICTION & OFFSET CATCH
         ===================================================================== */}
      {a4Op > 0 && (
        <div
          style={{
            opacity: a4Op,
            transform: `scale(${a4Zoom})`,
          }}
          className="absolute inset-0 flex flex-col items-center justify-center p-4 sm:p-8 gap-3"
        >
          <div className="w-full max-w-[1040px] flex items-center justify-between px-1">
            <div>
              <span className="font-label text-[10.5px] uppercase tracking-[0.1em] text-sage">
                Step 02 · Ask Notes &amp; Catch Contradictions
              </span>
              <h3
                className={`font-display font-semibold tracking-[-0.025em] text-ink ${
                  isVertical ? "text-[19px]" : "text-[26px]"
                }`}
              >
                Never memorize a{" "}
                <span className="font-editorial italic font-normal text-terracotta">
                  conflicting slide
                </span>{" "}
                again.
              </h3>
            </div>
            <span className="hidden sm:inline-flex px-3 py-1 rounded-full bg-status-info-bg text-status-info border border-status-info/25 font-label text-[11px]">
              5-State Neural Verification
            </span>
          </div>

          <div
            className={`w-full max-w-[1040px] grid gap-3.5 ${
              isVertical ? "grid-cols-1" : "grid-cols-[1.05fr_0.95fr]"
            }`}
          >
            {/* Left: Ask Notes Grounded Conversation */}
            <div className="bg-card rounded-lg border border-border shadow-editorial-md p-4 sm:p-5 flex flex-col justify-between gap-3">
              <div className="space-y-3">
                {/* Typing / Sent User Question */}
                <div className="flex justify-end">
                  <div className="max-w-[92%] bg-surface border border-border rounded-lg px-3.5 py-2 font-body text-[13px] text-ink">
                    {a4Typed}
                    {!a4Sent && (
                      <span className="inline-block w-[2px] h-3.5 bg-sage ml-0.5 align-middle" />
                    )}
                  </div>
                </div>

                {/* Grounded Claims Stream */}
                {a4Sent && (
                  <div className="space-y-2.5">
                    <div
                      style={{
                        opacity: a4Claim1,
                        transform: `translate3d(0, ${(1 - a4Claim1) * 12}px, 0)`,
                      }}
                      className="rounded-md px-3 py-2 font-body text-[13px] text-ink leading-relaxed"
                    >
                      Sleep deprivation impairs hippocampal encoding by up to 40% the next day.{" "}
                      <span className="inline-flex px-2 py-0.5 rounded-full bg-status-success-bg border border-status-success/20 text-status-success font-label text-[11px] ml-1">
                        ✓ Verified
                      </span>
                    </div>

                    <div
                      style={{
                        opacity: a4Claim2,
                        transform: `translate3d(0, ${(1 - a4Claim2) * 12}px, 0)`,
                      }}
                      className="rounded-md bg-status-info-bg/75 border-l-2 border-status-info px-3 py-2.5 font-body text-[13px] text-ink leading-relaxed"
                    >
                      Short naps of 20 minutes fully restore memory consolidation after sleep loss.{" "}
                      <span
                        style={{
                          opacity: clamp01(a4DisputePill),
                          transform: `scale(${Math.max(0.6, a4DisputePill)})`,
                        }}
                        className="inline-flex px-2.5 py-0.5 rounded-full bg-status-info text-canvas font-label text-[11px] ml-1"
                      >
                        ⇄ Sources Disagree
                      </span>
                    </div>

                    {!isVertical && (
                      <div
                        style={{
                          opacity: a4Claim3,
                          transform: `translate3d(0, ${(1 - a4Claim3) * 12}px, 0)`,
                        }}
                        className="rounded-md px-3 py-2 font-body text-[13px] text-ink leading-relaxed"
                      >
                        REM sleep boosts creative problem-solving across all age groups.{" "}
                        <span className="inline-flex px-2 py-0.5 rounded-full bg-status-warning-bg border border-status-warning/20 text-status-warning font-label text-[11px] ml-1">
                          ⚠ Missing Context
                        </span>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Prompt Pill */}
              <div className="flex items-center justify-between bg-surface border border-border rounded-full pl-3.5 pr-1.5 py-1">
                <span className="font-body text-[12px] text-ink-muted truncate">
                  {a4Sent ? "Ask a follow-up about your sources..." : "Press Enter to verify..."}
                </span>
                <span className="w-7 h-7 rounded-full bg-cta text-on-cta flex items-center justify-center text-[12px]">
                  ↑
                </span>
              </div>
            </div>

            {/* Right: Conflict Cards + Verbatim Source Reader Sweep */}
            <div className="bg-card rounded-lg border border-border shadow-editorial-md flex flex-col overflow-hidden">
              <div className="px-4 py-2 bg-surface border-b border-border flex items-center justify-between">
                <span className="font-label text-[11.5px] text-ink border-b-2 border-sage pb-1 -mb-2">
                  Chen &amp; Patel Study (2024).pdf
                </span>
                <span
                  style={{
                    opacity: clamp01(a4Saved),
                    transform: `scale(${Math.max(0.85, a4Saved)})`,
                  }}
                  className="px-2.5 py-0.5 rounded-full bg-status-success-bg border border-status-success/30 text-status-success font-label text-[11px]"
                >
                  ✓ Saved to Notes
                </span>
              </div>

              {/* Side-by-Side Conflict Callout */}
              <div className="p-3.5 bg-surface/60 border-b border-border grid grid-cols-2 gap-2.5">
                <div
                  style={{
                    opacity: a4ProofA,
                    transform: `translate3d(${(1 - a4ProofA) * -14}px, 0, 0)`,
                  }}
                  className="rounded-md bg-status-success-bg border border-status-success/25 p-2.5 space-y-1"
                >
                  <span className="block font-label text-[10.5px] text-status-success">
                    Supports · Lecture 04 (Slide 6)
                  </span>
                  <p className="font-body text-[11.5px] text-ink leading-snug">
                    &ldquo;Brief 20-minute naps restored recall scores in mild fatigue.&rdquo;
                  </p>
                </div>
                <div
                  style={{
                    opacity: a4ProofB,
                    transform: `translate3d(${(1 - a4ProofB) * 14}px, 0, 0)`,
                  }}
                  className="rounded-md bg-status-error-bg border border-status-error/25 p-2.5 space-y-1"
                >
                  <span className="block font-label text-[10.5px] text-status-error">
                    Disagrees · Chen &amp; Patel (p. 11)
                  </span>
                  <p className="font-body text-[11.5px] text-ink leading-snug">
                    &ldquo;Naps under 30 minutes showed no recovery after full sleep loss.&rdquo;
                  </p>
                </div>
              </div>

              {/* Verbatim Source Passage with Animated Highlighter Sweep */}
              <div className="p-4 sm:p-5 space-y-2 flex-1">
                <div className="flex items-center justify-between font-mono text-[10.5px] text-ink-muted">
                  <span>Section 3.2 · Recovery Nap Duration</span>
                  <span>offsets 204:302</span>
                </div>
                <p className="font-body text-[13px] text-ink-secondary leading-[1.75]">
                  Participants assigned to the 24-hour wakefulness protocol completed a delayed word-pair recall battery.{" "}
                  <span
                    className="text-ink px-1 py-0.5 rounded-sm"
                    style={{
                      backgroundImage: "linear-gradient(90deg, #F8EAE9 0%, #F8EAE9 100%)",
                      backgroundRepeat: "no-repeat",
                      backgroundSize: `${a4HlSweep * 100}% 100%`,
                    }}
                  >
                    Naps under 30 minutes showed no statistically significant recovery after full sleep deprivation (p = 0.42),
                  </span>{" "}
                  whereas 90-minute cycles restored slow-wave spindle density.
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          ACT 5 (31.0s – 40.0s): PRACTICE QUIZ → 3D FLASHCARDS + ANKI EXPORT
         ===================================================================== */}
      {a5Op > 0 && (
        <div
          style={{ opacity: a5Op }}
          className="absolute inset-0 flex flex-col items-center justify-center p-4 sm:p-8 gap-4"
        >
          {/* Animated Gliding Top Tab Indicator */}
          <div className="flex flex-col items-center gap-2 text-center">
            <div className="relative inline-grid grid-cols-2 p-1 rounded-full bg-surface border border-border">
              <span
                style={{ transform: `translateX(${a5TabSlide * 100}%)` }}
                className="pointer-events-none absolute top-1 bottom-1 left-1 w-[calc(50%-4px)] rounded-full bg-card border border-border shadow-editorial"
              />
              <span
                className={`relative z-10 px-4 py-1 font-label text-[12px] ${
                  !a5IsFlashcard ? "text-ink" : "text-ink-muted"
                }`}
              >
                Practice Quiz
              </span>
              <span
                className={`relative z-10 px-4 py-1 font-label text-[12px] ${
                  a5IsFlashcard ? "text-ink" : "text-ink-muted"
                }`}
              >
                3D Flashcards
              </span>
            </div>
            <h3
              className={`font-display font-semibold tracking-[-0.025em] text-ink ${
                isVertical ? "text-[22px]" : "text-[30px]"
              }`}
            >
              {!a5IsFlashcard ? (
                <>
                  Practice exams locked to{" "}
                  <span className="font-editorial italic font-normal text-sage">
                    your syllabus.
                  </span>
                </>
              ) : (
                <>
                  Active recall with{" "}
                  <span className="font-editorial italic font-normal text-sage">
                    one-click Anki export.
                  </span>
                </>
              )}
            </h3>
          </div>

          {/* Sub-scene 5A: Practice Quiz */}
          {a5QuizIn > 0 && (
            <div
              style={{
                opacity: a5QuizIn,
                transform: `translate3d(0, ${(1 - a5QuizIn) * 16}px, 0)`,
              }}
              className="w-full max-w-[740px] bg-card rounded-lg border border-border shadow-editorial-md p-5 sm:p-6 space-y-4"
            >
              <div className="space-y-1.5">
                <div className="flex items-center justify-between font-label text-[12px] text-ink-secondary">
                  <span>Question 4 of 5</span>
                  <span className="font-mono text-sage">
                    Score {a5QuizPick > 0.4 ? "4/4" : "3/3"}
                  </span>
                </div>
                <div className="h-1.5 w-full rounded-full bg-surface overflow-hidden">
                  <div
                    className="h-full rounded-full bg-sage"
                    style={{ width: `${60 + 20 * a5QuizPick}%` }}
                  />
                </div>
              </div>

              <p className="font-title text-[16px] sm:text-[17px] text-ink">
                Under 24-hour total sleep deprivation, which nap duration restored slow-wave spindle density in Chen &amp; Patel (2024)?
              </p>

              <div className="space-y-2">
                {[
                  { letter: "A", text: "15-minute power nap", correct: false },
                  { letter: "B", text: "90-minute full sleep cycle", correct: true },
                  { letter: "C", text: "20-minute nap plus caffeine", correct: false },
                ].map((opt) => {
                  const chosen = opt.correct && a5QuizPick > 0.3;
                  return (
                    <div
                      key={opt.letter}
                      style={{
                        backgroundColor: chosen ? "#E8F1EB" : "#FFFFFF",
                        borderColor: chosen ? "rgba(61,107,76,0.45)" : "#E4E1D8",
                        color: chosen ? "#3D6B4C" : "#1E221A",
                      }}
                      className="rounded-md border px-3.5 py-2.5 flex items-center justify-between gap-3 font-body text-[13.5px]"
                    >
                      <div className="flex items-center gap-3">
                        <span
                          style={{
                            backgroundColor: chosen ? "#3D6B4C" : "#F3F1EC",
                            color: chosen ? "#FAF9F6" : "#5C6056",
                          }}
                          className="w-6 h-6 rounded-full font-mono text-[11.5px] flex items-center justify-center shrink-0"
                        >
                          {opt.letter}
                        </span>
                        <span>{opt.text}</span>
                      </div>
                      {chosen && (
                        <span className="font-label text-[12px] text-status-success">
                          ✓ Correct
                        </span>
                      )}
                    </div>
                  );
                })}
              </div>

              <div
                style={{
                  opacity: a5QuizExplain,
                  transform: `translate3d(0, ${(1 - a5QuizExplain) * 10}px, 0)`,
                }}
                className="rounded-md bg-surface border border-border px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[12.5px]"
              >
                <span className="text-ink-secondary">
                  90-minute cycles restored slow-wave spindle density (p = 0.42 for &lt;30m naps).
                </span>
                <span className="font-label text-sage">
                  Show in Chen &amp; Patel Study →
                </span>
              </div>
            </div>
          )}

          {/* Sub-scene 5B: 3D Flipping Flashcard */}
          {a5FcIn > 0 && (
            <div
              style={{
                opacity: a5FcIn,
                transform: `translate3d(0, ${(1 - a5FcIn) * 16}px, 0)`,
              }}
              className="w-full max-w-[640px] space-y-4"
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-label text-[12.5px] text-ink-secondary">
                    {a5Mastered > 0.4 ? "7 of 8 mastered" : "6 of 8 mastered"}
                  </span>
                  <span
                    style={{
                      transform: `scale(${0.92 + 0.08 * clamp01(a5AnkiPulse)})`,
                    }}
                    className="px-3 py-1 rounded-full bg-sage-soft border border-sage/30 font-label text-[11.5px] text-sage"
                  >
                    Export Anki .csv ✓
                  </span>
                </div>
                <div className="h-1.5 w-full rounded-full bg-surface overflow-hidden">
                  <div
                    className="h-full rounded-full bg-status-success"
                    style={{ width: `${75 + 12.5 * a5Mastered}%` }}
                  />
                </div>
              </div>

              <div className="flip-scene w-full">
                <div
                  style={{ transform: `rotateY(${a5FlipDeg}deg)` }}
                  className="relative w-full min-h-[250px] [transform-style:preserve-3d]"
                >
                  {/* Front */}
                  <div className="flip-face absolute inset-0 rounded-xl border border-border bg-surface shadow-editorial-md p-6 flex flex-col justify-between">
                    <div className="flex items-center justify-between font-label text-[11px] text-ink-muted">
                      <span className="uppercase tracking-[0.08em]">Prompt</span>
                      <span className="font-mono">3 / 8</span>
                    </div>
                    <p className="font-title text-[20px] text-ink text-center my-auto px-4 leading-snug">
                      How much does sleep deprivation reduce next-day hippocampal encoding?
                    </p>
                    <p className="text-center font-mono text-[11px] text-ink-muted">
                      Press Space to flip
                    </p>
                  </div>

                  {/* Back */}
                  <div className="flip-face flip-back absolute inset-0 rounded-xl border border-sage/35 bg-sage-soft shadow-editorial-md p-6 flex flex-col justify-between">
                    <div className="flex items-center justify-between font-label text-[11px] text-sage">
                      <span className="uppercase tracking-[0.08em]">Grounded Answer</span>
                      <span>Stanford Sleep Lecture</span>
                    </div>
                    <p className="font-body text-[18px] text-ink text-center my-auto px-4 leading-relaxed">
                      Sleep deprivation impairs hippocampal encoding by up to <strong>40%</strong> the following day.
                    </p>
                    <div className="flex items-center justify-between text-[12px]">
                      <span className="font-label text-sage">
                        Jump to exact line [14:22] →
                      </span>
                      <span className="px-3 py-0.5 rounded-full bg-status-success-bg border border-status-success/30 text-status-success font-label text-[11.5px]">
                        ✓ Mastered
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* =====================================================================
          ACT 6 (40.0s – 48.0s): STUDY SHEET EXPORT + WRITING STUDIO POLISH
         ===================================================================== */}
      {a6Op > 0 && (
        <div
          style={{ opacity: a6Op }}
          className="absolute inset-0 flex flex-col items-center justify-center p-4 sm:p-8 gap-4"
        >
          <div className="w-full max-w-[1040px] flex items-center justify-between px-1">
            <div>
              <span className="font-label text-[10.5px] uppercase tracking-[0.1em] text-terracotta">
                Step 04 · Exam Sheet &amp; Writing Studio
              </span>
              <h3
                className={`font-display font-semibold tracking-[-0.025em] text-ink ${
                  isVertical ? "text-[20px]" : "text-[26px]"
                }`}
              >
                Export verified sheets.{" "}
                <span className="font-editorial italic font-normal text-sage">
                  Write like a person.
                </span>
              </h3>
            </div>
          </div>

          <div
            className={`w-full max-w-[1040px] grid gap-4 ${
              isVertical ? "grid-cols-1" : "grid-cols-2"
            }`}
          >
            {/* Left: Exam Study Sheet + PDF/Markdown Export */}
            <div
              style={{
                opacity: a6Sheet,
                transform: `translate3d(${(1 - a6Sheet) * -20}px, 0, 0)`,
              }}
              className="bg-card rounded-lg border border-border shadow-editorial-md p-5 flex flex-col justify-between gap-3"
            >
              <div className="flex items-center justify-between border-b border-border pb-2.5">
                <span className="font-title text-[14.5px] text-ink">Exam Study Sheet</span>
                <div className="flex items-center gap-1.5">
                  <span className="px-2.5 py-0.5 rounded-full bg-surface border border-border font-label text-[11px] text-ink-secondary">
                    Export .md
                  </span>
                  <span
                    style={{ transform: `scale(${0.92 + 0.08 * clamp01(a6PdfBtn)})` }}
                    className="px-2.5 py-0.5 rounded-full bg-sage-soft border border-sage/30 font-label text-[11px] text-sage"
                  >
                    Print / PDF
                  </span>
                </div>
              </div>

              <div className="space-y-2.5 font-body text-[12.5px] text-ink leading-relaxed">
                <div className="rounded-md bg-surface/70 px-3 py-2">
                  Hippocampal encoding drops up to 40% after one sleepless night.{" "}
                  <span className="px-2 py-0.5 rounded-full bg-status-success-bg text-status-success font-label text-[10.5px]">
                    ✓ Verified
                  </span>
                </div>
                <div className="rounded-md bg-status-info-bg/55 border-l-2 border-status-info px-3 py-2">
                  20-minute naps help mild fatigue, not 24-hour total deprivation.{" "}
                  <span className="px-2 py-0.5 rounded-full bg-status-info-bg text-status-info font-label text-[10.5px]">
                    ⇄ Sources Disagree
                  </span>
                </div>
                {!isVertical && (
                  <div className="rounded-md bg-surface/70 px-3 py-2">
                    90-minute recovery naps restore slow-wave sleep spindles.{" "}
                    <span className="px-2 py-0.5 rounded-full bg-status-success-bg text-status-success font-label text-[10.5px]">
                      ✓ Verified
                    </span>
                  </div>
                )}
              </div>
            </div>

            {/* Right: Writing Studio AI-Style Checker & Natural Voice Polisher */}
            <div
              style={{
                opacity: a6Write,
                transform: `translate3d(${(1 - a6Write) * 20}px, 0, 0)`,
              }}
              className="bg-card rounded-lg border border-border shadow-editorial-md p-5 space-y-3.5"
            >
              <div className="flex items-center justify-between">
                <div>
                  <span className="block font-label text-[10.5px] uppercase tracking-[0.08em] text-ink-muted">
                    Writing Studio · Naturalness Score
                  </span>
                  <div className="flex items-baseline gap-2 mt-0.5">
                    <span className="font-editorial text-[40px] leading-none text-status-success tabular-nums">
                      {a6Score}
                    </span>
                    <span className="font-body text-[12px] text-ink-muted">/100</span>
                    <span className="px-2 py-0.5 rounded-full bg-sage-soft text-sage font-mono text-[11px]">
                      42 → {a6Score}
                    </span>
                  </div>
                </div>
                <span className="px-2.5 py-1 rounded-full bg-status-success-bg border border-status-success/25 text-status-success font-label text-[11.5px]">
                  {a6Score >= 75 ? "Natural & Clear" : "Robotic Patterns"}
                </span>
              </div>

              <div className="h-1.5 w-full rounded-full bg-surface overflow-hidden">
                <div
                  className="h-full rounded-full bg-status-success"
                  style={{ width: `${a6Score}%` }}
                />
              </div>

              {/* Before -> After Text Morph */}
              <div className="rounded-md bg-surface border border-border p-3 font-body text-[12.5px] leading-relaxed">
                {a6PolishMix < 0.45 ? (
                  <p className="text-ink-secondary">
                    <span className="bg-status-error-bg text-status-error px-1 rounded-sm">
                      In today&apos;s fast-paced world, it is important to note that
                    </span>{" "}
                    students must{" "}
                    <span className="bg-status-error-bg text-status-error px-1 rounded-sm">
                      delve into
                    </span>{" "}
                    sleep hygiene to unlock memory retention.
                  </p>
                ) : (
                  <p className="text-ink">
                    Skipping sleep costs students nearly half their memory recall the next day. Protecting a full night&apos;s rest beats last-minute cramming.
                  </p>
                )}
              </div>

              <div className="grid grid-cols-4 gap-2 text-center">
                {[
                  { k: "Burstiness", v: `${Math.round(31 + 55 * a6PolishMix)}%` },
                  { k: "Vocab", v: `${Math.round(48 + 31 * a6PolishMix)}%` },
                  { k: "Clichés", v: `${Math.max(0, Math.round(3 * (1 - a6PolishMix)))}` },
                  { k: "Tone", v: "Natural" },
                ].map((tile) => (
                  <div
                    key={tile.k}
                    className="rounded-sm bg-surface border border-border py-1.5 px-1"
                  >
                    <p className="font-label text-[10px] text-ink-muted">{tile.k}</p>
                    <p className="font-mono text-[12px] text-ink tabular-nums">{tile.v}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          ACT 7 (48.0s – 54.5s): MEASURED ENGINEERING BENCHMARK PROOF
         ===================================================================== */}
      {a7Op > 0 && (
        <div
          style={{ opacity: a7Op }}
          className="absolute inset-0 flex flex-col items-center justify-center px-6 sm:px-14 text-center gap-6"
        >
          <div
            style={{
              opacity: a7Head,
              transform: `translate3d(0, ${(1 - a7Head) * 18}px, 0)`,
            }}
            className="space-y-1.5"
          >
            <span className="inline-block px-3 py-1 rounded-full bg-[#243027] text-[#84A58C] font-label text-[11px] uppercase tracking-[0.1em]">
              Measured, Not Marketed · 45-Claim Adversarial Benchmark
            </span>
            <h3
              className={`font-display font-semibold tracking-[-0.03em] text-[#FAF9F6] ${
                isVertical ? "text-[26px]" : "text-[38px] sm:text-[46px]"
              }`}
            >
              Verification as{" "}
              <span className="font-editorial italic font-normal text-[#84A58C]">
                systems engineering.
              </span>
            </h3>
          </div>

          <div
            className={`w-full max-w-[880px] grid gap-3 ${
              isVertical ? "grid-cols-2" : "grid-cols-4"
            }`}
          >
            {[
              { val: "82.5%", sub: "Macro-F1 Score", note: "+19.1 vs Naive RAG", p: a7M1, hi: "#84A58C" },
              { val: "88.9%", sub: "Conflict Recall", note: "Cross-doc disputes", p: a7M2, hi: "#FAF9F6" },
              { val: "0.0%", sub: "Hallucination Leak", note: "Zero ungrounded claims", p: a7M3, hi: "#84A58C" },
              { val: "100%", sub: "Offset Provenance", note: "Exact char spans", p: a7M4, hi: "#D4896A" },
            ].map((m) => (
              <div
                key={m.sub}
                style={{
                  opacity: m.p,
                  transform: `translate3d(0, ${(1 - m.p) * 20}px, 0)`,
                }}
                className="rounded-lg bg-[#252A21] border border-[#31372C] p-4 sm:p-5 text-left space-y-1"
              >
                <p
                  style={{ color: m.hi }}
                  className="font-editorial text-[42px] sm:text-[48px] leading-none tabular-nums"
                >
                  {m.val}
                </p>
                <p className="font-label text-[12.5px] text-[#FAF9F6]">{m.sub}</p>
                <p className="font-mono text-[10.5px] text-[#A8ACA2]">{m.note}</p>
              </div>
            ))}
          </div>

          {/* Clean Ablation Comparison Bars */}
          <div className="w-full max-w-[620px] space-y-2.5 text-left">
            <div className="space-y-1">
              <div className="flex justify-between font-mono text-[11px] text-[#FAF9F6]">
                <span>verity (Full Local ONNX Engine)</span>
                <span className="text-[#84A58C]">82.5% Macro-F1</span>
              </div>
              <div className="h-2 w-full rounded-full bg-[#252A21] overflow-hidden">
                <div
                  className="h-full rounded-full bg-[#84A58C]"
                  style={{ width: `${82.5 * a7BarVerity}%` }}
                />
              </div>
            </div>
            <div className="space-y-1">
              <div className="flex justify-between font-mono text-[11px] text-[#A8ACA2]">
                <span>Naive RAG Baseline</span>
                <span>63.4% Macro-F1</span>
              </div>
              <div className="h-2 w-full rounded-full bg-[#252A21] overflow-hidden">
                <div
                  className="h-full rounded-full bg-[#5C6056]"
                  style={{ width: `${63.4 * a7BarNaive}%` }}
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          ACT 8 (54.5s – 60.0s): APPLE KEYNOTE FINALE
         ===================================================================== */}
      {a8Op > 0 && (
        <div
          style={{ opacity: a8Op }}
          className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center"
        >
          <div className="flex flex-col items-center">
            <div
              style={{
                clipPath: `inset(0 ${(1 - a8Ink) * 100}% 0 0)`,
              }}
              className="inline-flex items-baseline leading-none text-ink"
            >
              <span
                className={`font-editorial italic font-normal tracking-[-0.02em] pr-[1px] ${
                  isVertical ? "text-[82px]" : "text-[112px] sm:text-[130px]"
                }`}
              >
                ve
              </span>
              <span
                className={`font-display font-semibold tracking-[-0.045em] ${
                  isVertical ? "text-[64px]" : "text-[86px] sm:text-[102px]"
                }`}
              >
                rity
              </span>
            </div>

            <svg
              viewBox="0 0 240 24"
              fill="none"
              aria-hidden="true"
              className={`${
                isVertical ? "w-[190px]" : "w-[280px] sm:w-[320px]"
              } h-6 -mt-2 overflow-visible`}
            >
              <path
                d="M 8 16 C 56 21, 120 3, 176 13 C 202 17, 218 13, 232 8"
                stroke="#4A5D4E"
                strokeWidth="2.1"
                strokeLinecap="round"
                strokeDasharray="260"
                strokeDashoffset={260 * (1 - a8Stroke)}
              />
              <circle
                cx="233"
                cy="7.5"
                r="2.8"
                fill="#B86B4B"
                style={{
                  opacity: clamp01(a8Dot),
                  transformBox: "fill-box",
                  transformOrigin: "center",
                  transform: `scale(${Math.max(0.01, a8Dot)})`,
                }}
              />
            </svg>
          </div>

          <p
            style={{
              opacity: a8Tag,
              transform: `translate3d(0, ${(1 - a8Tag) * 14}px, 0)`,
            }}
            className={`mt-5 font-display font-medium tracking-[-0.025em] text-ink ${
              isVertical ? "text-[20px]" : "text-[26px] sm:text-[32px]"
            }`}
          >
            Think deeper.{" "}
            <span className="font-editorial italic font-normal text-sage">
              Study with proof.
            </span>
          </p>

          <div
            style={{
              opacity: a8Url,
              transform: `translate3d(0, ${(1 - a8Url) * 12}px, 0)`,
            }}
            className="mt-6 flex flex-col items-center gap-2"
          >
            <span className="px-5 py-2 rounded-full bg-cta text-on-cta font-mono text-[12.5px] tracking-tight">
              verity-alpha-wheat.vercel.app
            </span>
            <span className="font-body text-[12px] text-ink-muted">
              Free · Open Source · Local-First Neural Verification
            </span>
          </div>
        </div>
      )}

      {/* Subtle hairline progress bar */}
      <div className="pointer-events-none absolute bottom-0 inset-x-0 h-[2px] bg-border/30">
        <div
          className="h-full bg-sage"
          style={{ width: `${clamp01(t / PROMO_DURATION) * 100}%` }}
        />
      </div>
    </div>
  );
}
