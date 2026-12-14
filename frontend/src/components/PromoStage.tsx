"use client";

import React from "react";

export type PromoAspect = "16:9" | "9:16";

export const PROMO_DURATION = 30.0;

export const PROMO_SCENES = [
  { id: "hook", label: "01 · Hook", start: 0.0, end: 4.5 },
  { id: "brand", label: "02 · Wordmark", start: 4.5, end: 9.0 },
  { id: "ingest", label: "03 · Multimodal", start: 9.0, end: 14.5 },
  { id: "conflict", label: "04 · Proof Catch", start: 14.5, end: 20.5 },
  { id: "studio", label: "05 · Study Kit", start: 20.5, end: 26.0 },
  { id: "finale", label: "06 · Finale", start: 26.0, end: 30.0 },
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
  const c1 = 1.55;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(c - 1, 3) + c1 * Math.pow(c - 1, 2);
}

function sceneOpacity(t: number, start: number, end: number, fadeIn = 0.35, fadeOut = 0.35): number {
  if (t < start - 0.05 || t > end + 0.05) return 0;
  const enter = fadeIn > 0 ? easeOutCubic(prog(t, start, fadeIn)) : 1;
  const exit = fadeOut > 0 ? 1 - easeOutCubic(prog(t, end - fadeOut, fadeOut)) : 1;
  return clamp01(Math.min(enter, exit));
}

interface Props {
  time: number;
  aspect: PromoAspect;
  stageRef?: React.RefObject<HTMLDivElement | null>;
}

export function PromoStage({ time: t, aspect, stageRef }: Props) {
  const isVertical = aspect === "9:16";

  // Scene 1: Kinetic Hook (0.0 -> 4.5)
  const s1DarkPhase = t < 2.85;
  const s1Op = sceneOpacity(t, 0.0, 4.5, 0.15, 0.35);
  const s1L1 = easeOutExpo(prog(t, 0.25, 0.7));
  const s1L2 = easeOutExpo(prog(t, 1.05, 0.7));
  const s1L3 = easeOutExpo(prog(t, 1.85, 0.7));
  const s1Drop = easeOutExpo(prog(t, 2.88, 0.85));

  // Scene 2: Handwritten verity reveal (4.5 -> 9.0)
  const s2Op = sceneOpacity(t, 4.5, 9.0, 0.3, 0.4);
  const s2Ink = easeOutCubic(prog(t, 4.75, 1.25));
  const s2Stroke = easeOutCubic(prog(t, 5.15, 1.15));
  const s2Dot = easeOutBack(prog(t, 6.05, 0.45));
  const s2Sub = easeOutExpo(prog(t, 6.3, 0.85));
  const s2CamScale = 1.09 - 0.09 * easeOutCubic(prog(t, 4.5, 3.6));

  // Scene 3: Multimodal Magnetic Drop (9.0 -> 14.5)
  const s3Op = sceneOpacity(t, 9.0, 14.5, 0.35, 0.4);
  const s3Title = easeOutExpo(prog(t, 9.1, 0.7));
  const s3Cards = [
    {
      badge: "PPT",
      title: "Lecture 04 – Sleep Cycles.pptx",
      meta: "18 slides · Speaker notes extracted",
      isMedia: false,
      p: easeOutExpo(prog(t, 9.4, 0.75)),
    },
    {
      badge: "PDF",
      title: "Chen & Patel Study (2024).pdf",
      meta: "14 pages · Exact character offsets",
      isMedia: false,
      p: easeOutExpo(prog(t, 9.8, 0.75)),
    },
    {
      badge: "YT",
      title: "Stanford Sleep Neuroscience",
      meta: "42:18 · Timestamped transcript",
      isMedia: true,
      p: easeOutExpo(prog(t, 10.2, 0.75)),
    },
    {
      badge: "AUDIO",
      title: "Prof. Seminar Recording.m4a",
      meta: "Auto-transcribed · Ready to quiz",
      isMedia: true,
      p: easeOutExpo(prog(t, 10.6, 0.75)),
    },
  ];
  const s3Status = easeOutExpo(prog(t, 11.45, 0.7));

  // Scene 4: Contradiction Catch + Exact Highlight (14.5 -> 20.5)
  const s4Op = sceneOpacity(t, 14.5, 20.5, 0.35, 0.4);
  const s4Zoom = 0.94 + 0.06 * easeOutCubic(prog(t, 14.5, 2.2));
  const s4Claim = easeOutExpo(prog(t, 14.8, 0.7));
  const s4Pill = easeOutBack(prog(t, 15.65, 0.55));
  const s4CardA = easeOutExpo(prog(t, 16.25, 0.7));
  const s4CardB = easeOutExpo(prog(t, 16.65, 0.7));
  const s4Highlight = easeOutCubic(prog(t, 17.45, 1.1));

  // Scene 5: Study Studio Montage + Benchmarks (20.5 -> 26.0)
  const s5Op = sceneOpacity(t, 20.5, 26.0, 0.35, 0.4);
  const s5Head = easeOutExpo(prog(t, 20.6, 0.65));
  const s5Quiz = easeOutExpo(prog(t, 20.85, 0.7));
  const s5QuizPick = easeOutCubic(prog(t, 21.55, 0.45));
  const s5Card = easeOutExpo(prog(t, 21.65, 0.7));
  const s5FlipDeg = 180 * easeOutCubic(prog(t, 22.35, 0.95));
  const s5Write = easeOutExpo(prog(t, 22.55, 0.7));
  const s5ScoreProg = easeOutCubic(prog(t, 23.3, 1.25));
  const s5Score = Math.round(42 + 52 * s5ScoreProg);
  const s5Bench = easeOutExpo(prog(t, 24.15, 0.7));

  // Scene 6: Apple Keynote Finale (26.0 -> 30.0)
  const s6Op = sceneOpacity(t, 26.0, 30.0, 0.45, 0.0);
  const s6Ink = easeOutCubic(prog(t, 26.15, 1.0));
  const s6Stroke = easeOutCubic(prog(t, 26.55, 0.95));
  const s6Tag = easeOutExpo(prog(t, 27.2, 0.85));
  const s6Url = easeOutExpo(prog(t, 27.85, 0.8));

  return (
    <div
      ref={stageRef}
      className={`relative overflow-hidden select-none border border-border shadow-editorial-md transition-colors duration-300 ${
        isVertical
          ? "w-full max-w-[390px] aspect-[9/16] rounded-[24px]"
          : "w-full max-w-[1060px] aspect-[16/9] rounded-[20px]"
      }`}
      style={{
        backgroundColor: t < 2.85 ? "#1E221A" : "#FAF9F6",
      }}
    >
      {/* Subtle architectural paper hairline vignette */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            t < 2.85
              ? "radial-gradient(circle at 50% 42%, rgba(74,93,78,0.22), transparent 65%)"
              : "radial-gradient(circle at 50% 18%, rgba(232,237,233,0.75), transparent 62%)",
        }}
      />

      {/* ============================================================
          SCENE 1 (0.0s – 4.5s) — KINETIC APPLE TYPOGRAPHY HOOK
         ============================================================ */}
      {s1Op > 0 && (
        <div
          style={{ opacity: s1Op }}
          className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center"
        >
          {s1DarkPhase ? (
            <div className="space-y-2 sm:space-y-3">
              {[
                { text: "Your slides.", p: s1L1 },
                { text: "Your PDFs.", p: s1L2 },
                { text: "Your lectures.", p: s1L3 },
              ].map((line, i) => (
                <p
                  key={i}
                  style={{
                    opacity: line.p,
                    transform: `translate3d(0, ${(1 - line.p) * 28}px, 0) scale(${0.96 + 0.04 * line.p})`,
                  }}
                  className={`font-display font-semibold tracking-[-0.035em] text-[#FAF9F6] ${
                    isVertical ? "text-[34px] leading-[1.08]" : "text-[48px] sm:text-[62px] leading-[1.05]"
                  }`}
                >
                  {line.text}
                </p>
              ))}
            </div>
          ) : (
            <div
              style={{
                opacity: s1Drop,
                transform: `translate3d(0, ${(1 - s1Drop) * 22}px, 0) scale(${0.95 + 0.05 * s1Drop})`,
              }}
              className="space-y-2"
            >
              <span className="inline-block px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.1em]">
                No more guessing
              </span>
              <h2
                className={`font-display font-semibold tracking-[-0.035em] text-ink ${
                  isVertical ? "text-[38px] leading-[1.08]" : "text-[56px] sm:text-[72px] leading-[1.02]"
                }`}
              >
                Finally,{" "}
                <span className="font-editorial italic font-normal text-sage">
                  verified.
                </span>
              </h2>
            </div>
          )}
        </div>
      )}

      {/* ============================================================
          SCENE 2 (4.5s – 9.0s) — HANDWRITTEN VERITY INK REVEAL
         ============================================================ */}
      {s2Op > 0 && (
        <div
          style={{
            opacity: s2Op,
            transform: `scale(${s2CamScale})`,
          }}
          className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center"
        >
          <div className="flex flex-col items-center">
            <div
              style={{
                clipPath: `inset(0 ${(1 - s2Ink) * 100}% 0 0)`,
                transform: `translate3d(0, ${(1 - s2Ink) * 8}px, 0)`,
              }}
              className="inline-flex items-baseline leading-none text-ink"
            >
              <span
                className={`font-editorial italic font-normal tracking-[-0.02em] pr-[1px] ${
                  isVertical ? "text-[76px]" : "text-[104px] sm:text-[124px]"
                }`}
              >
                ve
              </span>
              <span
                className={`font-display font-semibold tracking-[-0.045em] ${
                  isVertical ? "text-[60px]" : "text-[82px] sm:text-[98px]"
                }`}
              >
                rity
              </span>
            </div>

            <svg
              viewBox="0 0 240 24"
              fill="none"
              aria-hidden="true"
              className={`${isVertical ? "w-[185px]" : "w-[260px] sm:w-[300px]"} h-6 -mt-2 overflow-visible`}
            >
              <path
                d="M 8 16 C 56 21, 120 3, 176 13 C 202 17, 218 13, 232 8"
                stroke="#4A5D4E"
                strokeWidth="2"
                strokeLinecap="round"
                strokeDasharray="260"
                strokeDashoffset={260 * (1 - s2Stroke)}
              />
              <circle
                cx="233"
                cy="7.5"
                r="2.6"
                fill="#B86B4B"
                style={{
                  opacity: clamp01(s2Dot),
                  transformBox: "fill-box",
                  transformOrigin: "center",
                  transform: `scale(${Math.max(0.01, s2Dot)})`,
                }}
              />
            </svg>
          </div>

          <p
            style={{
              opacity: s2Sub,
              transform: `translate3d(0, ${(1 - s2Sub) * 16}px, 0)`,
            }}
            className={`mt-5 font-body text-ink-secondary max-w-md ${
              isVertical ? "text-[14px]" : "text-[17px] sm:text-[19px]"
            }`}
          >
            An editorial study workspace where every answer is anchored to your exact readings.
          </p>
        </div>
      )}

      {/* ============================================================
          SCENE 3 (9.0s – 14.5s) — MULTIMODAL MAGNETIC DROP
         ============================================================ */}
      {s3Op > 0 && (
        <div
          style={{ opacity: s3Op }}
          className="absolute inset-0 flex flex-col items-center justify-center px-6 sm:px-12"
        >
          <div
            style={{
              opacity: s3Title,
              transform: `translate3d(0, ${(1 - s3Title) * 18}px, 0)`,
            }}
            className="text-center mb-5 sm:mb-7 space-y-1.5"
          >
            <span className="inline-block px-3 py-0.5 rounded-full bg-sage-soft text-sage font-label text-[10.5px] uppercase tracking-[0.09em]">
              Drop Anything
            </span>
            <h3
              className={`font-display font-semibold tracking-[-0.03em] text-ink ${
                isVertical ? "text-[25px] leading-tight" : "text-[34px] sm:text-[42px] leading-tight"
              }`}
            >
              Slides, PDFs, audio,{" "}
              <span className="font-editorial italic font-normal text-sage">
                even YouTube.
              </span>
            </h3>
          </div>

          <div
            className={`w-full max-w-[740px] grid gap-3 ${
              isVertical ? "grid-cols-1" : "grid-cols-2"
            }`}
            style={{ perspective: "1000px" }}
          >
            {s3Cards.map((c, idx) => {
              const offsetX = idx % 2 === 0 ? -36 : 36;
              return (
                <div
                  key={c.title}
                  style={{
                    opacity: c.p,
                    transform: `translate3d(${(1 - c.p) * offsetX}px, ${(1 - c.p) * 20}px, 0) rotateX(${(1 - c.p) * 10}deg)`,
                  }}
                  className="bg-card rounded-lg border border-border shadow-editorial p-3.5 sm:p-4 flex items-center gap-3"
                >
                  <span
                    className={`px-2 h-8 min-w-[44px] rounded-sm border font-mono text-[10.5px] font-semibold flex items-center justify-center shrink-0 ${
                      c.isMedia
                        ? "bg-terracotta-soft border-terracotta/25 text-terracotta"
                        : "bg-surface border-border text-sage"
                    }`}
                  >
                    {c.badge}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="font-label text-[13px] sm:text-[13.5px] text-ink truncate">
                      {c.title}
                    </p>
                    <p className="font-body text-[11.5px] text-ink-muted truncate">
                      {c.meta}
                    </p>
                  </div>
                  <span className="w-2 h-2 rounded-full bg-status-success shrink-0" />
                </div>
              );
            })}
          </div>

          <div
            style={{
              opacity: s3Status,
              transform: `translate3d(0, ${(1 - s3Status) * 12}px, 0)`,
            }}
            className="mt-5 inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-card border border-border shadow-editorial font-mono text-[11px] text-ink-secondary"
          >
            <span className="w-2 h-2 rounded-full bg-sage" />
            <span>4 sources indexed · 100% character-offset provenance</span>
          </div>
        </div>
      )}

      {/* ============================================================
          SCENE 4 (14.5s – 20.5s) — CONTRADICTION CATCH + EXACT PROOF
         ============================================================ */}
      {s4Op > 0 && (
        <div
          style={{
            opacity: s4Op,
            transform: `scale(${s4Zoom})`,
          }}
          className="absolute inset-0 flex flex-col items-center justify-center px-5 sm:px-12"
        >
          <div className="w-full max-w-[820px] space-y-3 sm:space-y-4">
            <div className="flex items-center justify-between px-1">
              <span className="font-label text-[11px] uppercase tracking-[0.09em] text-sage">
                Catches conflicts before exam day
              </span>
              <span className="font-mono text-[11px] text-ink-muted">
                BIO 201 · Sleep &amp; Memory
              </span>
            </div>

            {/* Grounded Claim Card */}
            <div
              style={{
                opacity: s4Claim,
                transform: `translate3d(0, ${(1 - s4Claim) * 18}px, 0)`,
              }}
              className="bg-card rounded-lg border border-border shadow-editorial-md p-4 sm:p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center gap-2">
                <p
                  className={`font-body text-ink leading-relaxed ${
                    isVertical ? "text-[13.5px]" : "text-[15.5px]"
                  }`}
                >
                  Short naps of 20 minutes fully restore memory consolidation after sleep loss.
                </p>
                <span
                  style={{
                    opacity: clamp01(s4Pill),
                    transform: `scale(${Math.max(0.5, s4Pill)})`,
                  }}
                  className="inline-flex items-center gap-1 px-3 py-0.5 rounded-full bg-status-info-bg border border-status-info/25 text-status-info font-label text-[12px]"
                >
                  ⇄ Sources Disagree
                </span>
              </div>

              {/* Side-by-Side Conflict Proof */}
              <div className={`grid gap-2.5 ${isVertical ? "grid-cols-1" : "grid-cols-2"}`}>
                <div
                  style={{
                    opacity: s4CardA,
                    transform: `translate3d(${(1 - s4CardA) * -18}px, 0, 0)`,
                  }}
                  className="rounded-md bg-status-success-bg border border-status-success/25 p-3 space-y-1"
                >
                  <span className="block font-label text-[11px] text-status-success">
                    Supports · Lecture 04 (Slide 6)
                  </span>
                  <p className="font-body text-[12.5px] text-ink leading-snug">
                    &ldquo;Brief 20-minute naps restored recall scores to baseline in mild fatigue tests.&rdquo;
                  </p>
                </div>

                <div
                  style={{
                    opacity: s4CardB,
                    transform: `translate3d(${(1 - s4CardB) * 18}px, 0, 0)`,
                  }}
                  className="rounded-md bg-status-error-bg border border-status-error/25 p-3 space-y-1"
                >
                  <span className="block font-label text-[11px] text-status-error">
                    Disagrees · Chen &amp; Patel Study (p. 11)
                  </span>
                  <p className="font-body text-[12.5px] text-ink leading-snug">
                    &ldquo;Naps under 30 minutes showed no statistically significant recovery after full sleep deprivation.&rdquo;
                  </p>
                </div>
              </div>

              {/* Animated Verbatim Source Reader Sweep */}
              <div className="rounded-md bg-surface border border-border p-3.5 space-y-1">
                <div className="flex items-center justify-between font-mono text-[10.5px] text-ink-muted">
                  <span>Source Reader · Chen &amp; Patel Study.pdf</span>
                  <span>chars 204:302</span>
                </div>
                <p className="font-body text-[12.5px] sm:text-[13.5px] text-ink-secondary leading-relaxed">
                  Participants completed a delayed word-pair recall battery following recovery naps.{" "}
                  <span
                    className="relative inline px-1 py-0.5 rounded-sm text-ink"
                    style={{
                      backgroundImage: "linear-gradient(90deg, #E8EDE9 0%, #E8EDE9 100%)",
                      backgroundRepeat: "no-repeat",
                      backgroundSize: `${s4Highlight * 100}% 100%`,
                    }}
                  >
                    Naps under 30 minutes showed no statistically significant recovery after full sleep deprivation (p = 0.42).
                  </span>
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ============================================================
          SCENE 5 (20.5s – 26.0s) — STUDY STUDIO BENTO & PROOF
         ============================================================ */}
      {s5Op > 0 && (
        <div
          style={{ opacity: s5Op }}
          className="absolute inset-0 flex flex-col items-center justify-center px-5 sm:px-10 gap-3.5 sm:gap-5"
        >
          <div
            style={{
              opacity: s5Head,
              transform: `translate3d(0, ${(1 - s5Head) * 14}px, 0)`,
            }}
            className="text-center"
          >
            <h3
              className={`font-display font-semibold tracking-[-0.03em] text-ink ${
                isVertical ? "text-[23px]" : "text-[32px] sm:text-[38px]"
              }`}
            >
              Quiz. Flip.{" "}
              <span className="font-editorial italic font-normal text-sage">
                Write naturally.
              </span>
            </h3>
          </div>

          <div
            className={`w-full max-w-[920px] grid gap-3 ${
              isVertical ? "grid-cols-1" : "grid-cols-3"
            }`}
          >
            {/* Card 1: Source-Locked Practice Quiz */}
            <div
              style={{
                opacity: s5Quiz,
                transform: `translate3d(0, ${(1 - s5Quiz) * 20}px, 0)`,
              }}
              className="bg-card rounded-lg border border-border shadow-editorial p-4 flex flex-col justify-between gap-2.5"
            >
              <div className="flex items-center justify-between">
                <span className="font-label text-[10.5px] uppercase tracking-[0.08em] text-sage">
                  Practice Quiz
                </span>
                <span className="font-mono text-[11px] text-ink-muted">5 / 5</span>
              </div>
              <p className="font-label text-[13px] text-ink leading-snug">
                What clears adenosine buildup in mild fatigue?
              </p>
              <div
                style={{
                  backgroundColor: s5QuizPick > 0.35 ? "#E8F1EB" : "#F3F1EC",
                  borderColor: s5QuizPick > 0.35 ? "rgba(61,107,76,0.4)" : "#E4E1D8",
                  color: s5QuizPick > 0.35 ? "#3D6B4C" : "#1E221A",
                }}
                className="rounded-md border px-3 py-2 font-body text-[12px] transition-colors flex items-center justify-between"
              >
                <span>B · Brief 20-minute nap</span>
                <span style={{ opacity: s5QuizPick }} className="font-label text-[11px]">
                  ✓ Correct
                </span>
              </div>
            </div>

            {/* Card 2: 3D Flipping Flashcard */}
            <div
              style={{
                opacity: s5Card,
                transform: `translate3d(0, ${(1 - s5Card) * 20}px, 0)`,
              }}
              className="flip-scene"
            >
              <div
                style={{ transform: `rotateY(${s5FlipDeg}deg)` }}
                className="relative w-full min-h-[146px] [transform-style:preserve-3d]"
              >
                {/* Front */}
                <div className="flip-face absolute inset-0 bg-surface rounded-lg border border-border p-4 flex flex-col justify-between">
                  <span className="font-label text-[10.5px] uppercase tracking-[0.08em] text-ink-muted">
                    Flashcard · Prompt
                  </span>
                  <p className="font-title text-[13.5px] text-ink text-center my-auto">
                    How much does sleep loss impair hippocampal encoding?
                  </p>
                  <span className="text-center font-mono text-[10px] text-ink-muted">
                    Space to flip
                  </span>
                </div>
                {/* Back */}
                <div className="flip-face flip-back absolute inset-0 bg-sage-soft rounded-lg border border-sage/35 p-4 flex flex-col justify-between">
                  <div className="flex items-center justify-between">
                    <span className="font-label text-[10.5px] uppercase tracking-[0.08em] text-sage">
                      Answer
                    </span>
                    <span className="font-mono text-[10px] text-sage">Anki CSV ✓</span>
                  </div>
                  <p className="font-body text-[12.5px] text-ink text-center my-auto">
                    Up to 40% reduction in next-day memory encoding.
                  </p>
                  <span className="text-center font-label text-[10.5px] text-sage">
                    Lecture 04 · Exact line →
                  </span>
                </div>
              </div>
            </div>

            {/* Card 3: Writing Studio Naturalness Score */}
            <div
              style={{
                opacity: s5Write,
                transform: `translate3d(0, ${(1 - s5Write) * 20}px, 0)`,
              }}
              className="bg-card rounded-lg border border-border shadow-editorial p-4 flex flex-col justify-between gap-2.5"
            >
              <div className="flex items-center justify-between">
                <span className="font-label text-[10.5px] uppercase tracking-[0.08em] text-terracotta">
                  Writing Studio
                </span>
                <span className="font-mono text-[10.5px] text-sage bg-sage-soft px-2 py-0.5 rounded-full">
                  42 → {s5Score}
                </span>
              </div>
              <div className="flex items-baseline gap-1.5">
                <span className="font-editorial text-[36px] leading-none text-status-success tabular-nums">
                  {s5Score}
                </span>
                <span className="font-body text-[12px] text-ink-muted">/100 Natural</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-surface overflow-hidden">
                <div
                  className="h-full rounded-full bg-status-success"
                  style={{ width: `${s5Score}%` }}
                />
              </div>
              <p className="font-body text-[11.5px] text-ink-secondary">
                Clichés removed · Natural rhythm restored
              </p>
            </div>
          </div>

          {/* Real Benchmark Proof Strip */}
          <div
            style={{
              opacity: s5Bench,
              transform: `translate3d(0, ${(1 - s5Bench) * 12}px, 0)`,
            }}
            className={`w-full max-w-[920px] bg-surface rounded-lg border border-border px-4 py-2.5 grid gap-2 text-center ${
              isVertical ? "grid-cols-3" : "grid-cols-3"
            }`}
          >
            <div>
              <p className="font-mono text-[14px] sm:text-[16px] font-semibold text-ink tabular-nums">
                82.5%
              </p>
              <p className="font-body text-[10.5px] text-ink-muted">
                Macro-F1 (+19.1 vs RAG)
              </p>
            </div>
            <div className="border-x border-border">
              <p className="font-mono text-[14px] sm:text-[16px] font-semibold text-status-success tabular-nums">
                0.0%
              </p>
              <p className="font-body text-[10.5px] text-ink-muted">
                Hallucination Leak
              </p>
            </div>
            <div>
              <p className="font-mono text-[14px] sm:text-[16px] font-semibold text-sage tabular-nums">
                100%
              </p>
              <p className="font-body text-[10.5px] text-ink-muted">
                Exact Offset Provenance
              </p>
            </div>
          </div>
        </div>
      )}

      {/* ============================================================
          SCENE 6 (26.0s – 30.0s) — APPLE KEYNOTE FINALE
         ============================================================ */}
      {s6Op > 0 && (
        <div
          style={{ opacity: s6Op }}
          className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center"
        >
          <div className="flex flex-col items-center">
            <div
              style={{
                clipPath: `inset(0 ${(1 - s6Ink) * 100}% 0 0)`,
              }}
              className="inline-flex items-baseline leading-none text-ink"
            >
              <span
                className={`font-editorial italic font-normal tracking-[-0.02em] pr-[1px] ${
                  isVertical ? "text-[72px]" : "text-[96px] sm:text-[112px]"
                }`}
              >
                ve
              </span>
              <span
                className={`font-display font-semibold tracking-[-0.045em] ${
                  isVertical ? "text-[56px]" : "text-[76px] sm:text-[88px]"
                }`}
              >
                rity
              </span>
            </div>

            <svg
              viewBox="0 0 240 24"
              fill="none"
              aria-hidden="true"
              className={`${isVertical ? "w-[175px]" : "w-[240px]"} h-5 -mt-1.5 overflow-visible`}
            >
              <path
                d="M 8 16 C 56 21, 120 3, 176 13 C 202 17, 218 13, 232 8"
                stroke="#4A5D4E"
                strokeWidth="2"
                strokeLinecap="round"
                strokeDasharray="260"
                strokeDashoffset={260 * (1 - s6Stroke)}
              />
            </svg>
          </div>

          <p
            style={{
              opacity: s6Tag,
              transform: `translate3d(0, ${(1 - s6Tag) * 14}px, 0)`,
            }}
            className={`mt-4 font-display font-medium tracking-[-0.02em] text-ink ${
              isVertical ? "text-[18px]" : "text-[22px] sm:text-[26px]"
            }`}
          >
            Think deeper.{" "}
            <span className="font-editorial italic font-normal text-sage">
              Study with proof.
            </span>
          </p>

          <div
            style={{
              opacity: s6Url,
              transform: `translate3d(0, ${(1 - s6Url) * 10}px, 0)`,
            }}
            className="mt-5 px-4 py-1.5 rounded-full bg-cta text-on-cta font-mono text-[11.5px] tracking-tight"
          >
            verity-alpha-wheat.vercel.app
          </div>
        </div>
      )}

      {/* Subtle bottom hairline progress bar inside stage */}
      <div className="pointer-events-none absolute bottom-0 inset-x-0 h-[2px] bg-border/40">
        <div
          className="h-full bg-sage"
          style={{ width: `${clamp01(t / PROMO_DURATION) * 100}%` }}
        />
      </div>
    </div>
  );
}
