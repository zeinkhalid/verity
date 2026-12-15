"use client";

import { useEffect, useMemo, useState } from "react";
import { exportFlashcardsAnkiCsv } from "@/lib/export";
import type { FlashcardRecord, SourceFocusSpan, SpacedRating } from "@/lib/types";

interface Props {
  workspaceName: string;
  cards: FlashcardRecord[];
  generating: boolean;
  hasSources: boolean;
  onGenerate: (topic: string) => void;
  onToggleMastered: (cardId: string, mastered: boolean) => void;
  onRateCard: (cardId: string, rating: SpacedRating) => void;
  onDeleteCard: (cardId: string) => void;
  onJumpToSource: (span: SourceFocusSpan) => void;
}

function isCardDue(card: FlashcardRecord): boolean {
  if (!card.next_review_at) return true;
  return new Date(card.next_review_at).getTime() <= Date.now();
}

function formatDueBadge(card: FlashcardRecord): string {
  if (!card.next_review_at) return "New";
  const diffMs = new Date(card.next_review_at).getTime() - Date.now();
  if (diffMs <= 0) return "Due now";
  const hrs = Math.round(diffMs / (1000 * 60 * 60));
  if (hrs < 24) return `In ${Math.max(1, hrs)}h`;
  const days = Math.round(hrs / 24);
  return `In ${days}d`;
}

function nextIntervalHint(card: FlashcardRecord, rating: SpacedRating): string {
  const reps = card.repetitions ?? 0;
  const ivl = card.interval_days ?? 0;
  const ef = card.ease_factor ?? 2.5;
  if (rating === "again") return "10m";
  if (rating === "hard") return reps === 0 ? "1d" : `${Math.max(1, Math.round(ivl * 1.2))}d`;
  if (rating === "easy") return reps === 0 ? "4d" : `${Math.max(4, Math.round(ivl * ef * 1.3))}d`;
  if (reps === 0) return "1d";
  if (reps === 1) return "6d";
  return `${Math.max(1, Math.round(ivl * ef))}d`;
}

const RATING_OPTIONS: { id: SpacedRating; key: string; label: string; cls: string }[] = [
  {
    id: "again",
    key: "1",
    label: "Again",
    cls: "bg-status-error-bg/80 border-status-error/30 text-status-error hover:bg-status-error-bg",
  },
  {
    id: "hard",
    key: "2",
    label: "Hard",
    cls: "bg-status-warning-bg/80 border-status-warning/30 text-status-warning hover:bg-status-warning-bg",
  },
  {
    id: "good",
    key: "3",
    label: "Good",
    cls: "bg-sage-soft border-sage/30 text-sage hover:bg-sage-soft/80",
  },
  {
    id: "easy",
    key: "4",
    label: "Easy",
    cls: "bg-status-success-bg/80 border-status-success/30 text-status-success hover:bg-status-success-bg",
  },
];

export function FlashcardsPane({
  workspaceName,
  cards,
  generating,
  hasSources,
  onGenerate,
  onToggleMastered,
  onRateCard,
  onDeleteCard,
  onJumpToSource,
}: Props) {
  const [topic, setTopic] = useState<string>("");
  const [filterMode, setFilterMode] = useState<"all" | "due" | "learning">("all");
  const [shuffleOrder, setShuffleOrder] = useState<string[] | null>(null);
  const [idx, setIdx] = useState<number>(0);
  const [flipped, setFlipped] = useState<boolean>(false);

  const dueCount = useMemo(() => cards.filter(isCardDue).length, [cards]);

  const visibleCards = useMemo(() => {
    const base =
      filterMode === "due"
        ? cards.filter(isCardDue)
        : filterMode === "learning"
        ? cards.filter((c) => !c.mastered)
        : cards;
    if (!shuffleOrder) return base;
    const rank = new Map(shuffleOrder.map((id, pos) => [id, pos]));
    return [...base].sort((a, b) => (rank.get(a.card_id) ?? 9999) - (rank.get(b.card_id) ?? 9999));
  }, [cards, filterMode, shuffleOrder]);

  function handleShuffle() {
    const ids = cards.map((c) => c.card_id);
    for (let i = ids.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [ids[i], ids[j]] = [ids[j], ids[i]];
    }
    setShuffleOrder(ids);
    setIdx(0);
    setFlipped(false);
  }

  useEffect(() => {
    if (idx >= visibleCards.length) {
      setIdx(Math.max(0, visibleCards.length - 1));
    }
    setFlipped(false);
  }, [visibleCards.length, filterMode, idx]);

  const masteredCount = cards.filter((c) => c.mastered).length;
  const activeCard = visibleCards[idx] ?? null;

  function applyRating(card: FlashcardRecord, rating: SpacedRating) {
    onRateCard(card.card_id, rating);
    setFlipped(false);
    if (filterMode !== "due" && idx < visibleCards.length - 1) {
      setIdx((i) => Math.min(visibleCards.length - 1, i + 1));
    }
  }

  // Keyboard shortcuts: Space flip, Left/Right move, M master, 1-4 SM-2 rate when flipped
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (visibleCards.length === 0) return;

      if (e.code === "Space") {
        e.preventDefault();
        setFlipped((f) => !f);
      } else if (e.key === "ArrowRight") {
        setFlipped(false);
        setIdx((i) => Math.min(visibleCards.length - 1, i + 1));
      } else if (e.key === "ArrowLeft") {
        setFlipped(false);
        setIdx((i) => Math.max(0, i - 1));
      } else if (e.key.toLowerCase() === "m" && activeCard) {
        e.preventDefault();
        onToggleMastered(activeCard.card_id, !activeCard.mastered);
      } else if (flipped && activeCard && ["1", "2", "3", "4"].includes(e.key)) {
        e.preventDefault();
        const map: Record<string, SpacedRating> = {
          "1": "again",
          "2": "hard",
          "3": "good",
          "4": "easy",
        };
        applyRating(activeCard, map[e.key]);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!hasSources) {
    return (
      <div className="my-auto flex flex-col items-center text-center px-6 py-12 space-y-2 animate-fade-up">
        <h2 className="font-editorial text-[28px] text-ink">Flashcards</h2>
        <p className="font-body text-body-sm text-ink-secondary max-w-sm">
          Upload or paste your class notes first to build a spaced-repetition flashcard deck.
        </p>
      </div>
    );
  }

  if (generating) {
    return (
      <div className="py-8 space-y-4 animate-fade-up">
        <div className="flex items-center gap-2 text-body-sm text-sage">
          <span className="w-2 h-2 rounded-full bg-sage animate-pulse" />
          <span>Creating active-recall flashcards from your sources...</span>
        </div>
        <div className="h-56 w-full rounded-lg verity-shimmer" />
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full gap-4">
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
          placeholder="Optional topic (or leave blank for full deck)..."
          className="flex-1 bg-transparent border-0 p-0 font-body text-body-sm text-ink placeholder:text-ink-muted focus:ring-0 focus:outline-none"
        />
        <button
          type="submit"
          className="px-3.5 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md shrink-0 active:scale-[0.98] transition-all"
        >
          {cards.length > 0 ? "+ Generate More" : "Generate Deck"}
        </button>
      </form>

      {cards.length === 0 ? (
        <div className="my-auto flex flex-col items-center text-center px-6 py-10 space-y-4 animate-fade-up">
          <span className="px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
            SM-2 Spaced Repetition
          </span>
          <div className="space-y-1.5 max-w-sm">
            <h3 className="font-editorial text-[30px] leading-tight text-ink">
              Memorize with <em className="italic">clarity</em>.
            </h3>
            <p className="font-body text-body-sm text-ink-secondary">
              Flip through active-recall cards, rate how well you knew them (Again / Hard / Good / Easy), and jump straight to the exact proving line in your readings.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onGenerate(topic)}
            className="px-5 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
          >
            Build Flashcard Deck
          </button>
        </div>
      ) : (
        <>
          {/* Mastery Progress & Filter */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-label text-label-md text-ink-secondary">
                  {masteredCount}/{cards.length} mastered
                </span>
                <button
                  type="button"
                  onClick={handleShuffle}
                  className="px-2.5 py-0.5 rounded-full bg-surface border border-border font-label text-[11px] text-ink-secondary hover:text-ink hover:border-border-strong transition-colors"
                >
                  Shuffle
                </button>
                <button
                  type="button"
                  onClick={() => exportFlashcardsAnkiCsv(workspaceName, cards)}
                  className="px-2.5 py-0.5 rounded-full bg-surface border border-border font-label text-[11px] text-sage hover:bg-sage-soft transition-colors"
                >
                  Anki .csv
                </button>
              </div>
              <div className="inline-flex rounded-full bg-surface border border-border p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setFilterMode("all")}
                  className={`px-2.5 py-1 rounded-full font-label transition-colors ${
                    filterMode === "all"
                      ? "bg-card text-ink border border-border shadow-editorial"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  All ({cards.length})
                </button>
                <button
                  type="button"
                  onClick={() => setFilterMode("due")}
                  className={`px-2.5 py-1 rounded-full font-label transition-colors ${
                    filterMode === "due"
                      ? "bg-card text-ink border border-border shadow-editorial"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  Due ({dueCount})
                </button>
                <button
                  type="button"
                  onClick={() => setFilterMode("learning")}
                  className={`px-2.5 py-1 rounded-full font-label transition-colors ${
                    filterMode === "learning"
                      ? "bg-card text-ink border border-border shadow-editorial"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  Learning ({cards.length - masteredCount})
                </button>
              </div>
            </div>
            <div className="h-1.5 w-full rounded-full bg-surface overflow-hidden border border-border/50">
              <div
                className="h-full rounded-full bg-status-success transition-all duration-300 ease-spring"
                style={{
                  width: `${cards.length ? (masteredCount / cards.length) * 100 : 0}%`,
                }}
              />
            </div>
          </div>

          {activeCard ? (
            <div className="flex-1 flex flex-col justify-center gap-4">
              {/* 3D Flip Card */}
              <div className="flip-scene w-full">
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => setFlipped((f) => !f)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") setFlipped((f) => !f);
                  }}
                  className={`flip-card cursor-pointer w-full min-h-[250px] ${
                    flipped ? "flip-card-flipped" : ""
                  }`}
                >
                  {/* Front Face */}
                  <div className="flip-face absolute inset-0 rounded-lg border border-border bg-surface p-6 shadow-editorial flex flex-col justify-between">
                    <div className="flex items-center justify-between text-[11px] font-label text-ink-muted">
                      <span className="uppercase tracking-[0.08em]">
                        Prompt · {formatDueBadge(activeCard)}
                      </span>
                      <span className="font-mono tabular-nums">
                        {idx + 1} / {visibleCards.length}
                      </span>
                    </div>
                    <p className="font-title text-title-md text-ink text-center leading-relaxed text-pretty my-auto px-3">
                      {activeCard.front}
                    </p>
                    <p className="text-center font-body text-[12px] text-ink-muted">
                      Click or{" "}
                      <kbd className="font-mono bg-card px-1.5 py-0.5 rounded border border-border text-ink">
                        Space
                      </kbd>{" "}
                      to reveal answer
                    </p>
                  </div>

                  {/* Back Face */}
                  <div className="flip-face flip-back absolute inset-0 rounded-lg border border-sage/35 bg-sage-soft p-6 shadow-editorial flex flex-col justify-between">
                    <div className="flex items-center justify-between text-[11px] font-label text-sage">
                      <span className="uppercase tracking-[0.08em]">Answer</span>
                      <span className="truncate max-w-[65%]">{activeCard.source_doc_title}</span>
                    </div>
                    <p className="font-body text-body-md text-ink text-center leading-relaxed text-pretty my-auto px-3">
                      {activeCard.back}
                    </p>
                    <div className="flex items-center justify-center">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onJumpToSource({
                            doc_id: activeCard.source_doc_id,
                            doc_title: activeCard.source_doc_title,
                            start_char: activeCard.start_char,
                            end_char: activeCard.end_char,
                            quote: activeCard.source_quote,
                            tone: "blue",
                          });
                        }}
                        className="font-label text-label-md text-sage hover:underline"
                      >
                        Jump to exact line in {activeCard.source_doc_title} →
                      </button>
                    </div>
                  </div>
                </div>
              </div>

              {/* SM-2 Spaced Repetition Rating Bar (shown when flipped) */}
              {flipped ? (
                <div className="space-y-1.5 animate-fade-up">
                  <p className="text-center font-label text-[11px] uppercase tracking-[0.06em] text-ink-muted">
                    How well did you recall this? (Keys 1–4)
                  </p>
                  <div className="grid grid-cols-4 gap-2">
                    {RATING_OPTIONS.map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => applyRating(activeCard, opt.id)}
                        className={`rounded-md border px-2 py-2 flex flex-col items-center gap-0.5 transition-all active:scale-[0.97] ${opt.cls}`}
                      >
                        <span className="font-label text-[12px] font-medium">
                          {opt.label}
                        </span>
                        <span className="font-mono text-[10.5px] opacity-80">
                          {nextIntervalHint(activeCard, opt.id)}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}

              {/* Mastery & Navigation Controls */}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={idx === 0}
                    onClick={() => {
                      setFlipped(false);
                      setIdx((i) => Math.max(0, i - 1));
                    }}
                    className="px-3.5 py-1.5 rounded-full bg-surface border border-border font-label text-label-md text-ink disabled:opacity-40 hover:border-border-strong transition-colors"
                  >
                    ← Prev
                  </button>
                  <button
                    type="button"
                    disabled={idx >= visibleCards.length - 1}
                    onClick={() => {
                      setFlipped(false);
                      setIdx((i) => Math.min(visibleCards.length - 1, i + 1));
                    }}
                    className="px-3.5 py-1.5 rounded-full bg-surface border border-border font-label text-label-md text-ink disabled:opacity-40 hover:border-border-strong transition-colors"
                  >
                    Next →
                  </button>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => onToggleMastered(activeCard.card_id, !activeCard.mastered)}
                    className={`px-3.5 py-1.5 rounded-full font-label text-label-md border transition-colors duration-state-change ${
                      activeCard.mastered
                        ? "bg-status-success-bg border-status-success/35 text-status-success"
                        : "bg-surface border-border text-ink hover:border-sage"
                    }`}
                  >
                    {activeCard.mastered ? "✓ Mastered" : "Mark Got It (M)"}
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteCard(activeCard.card_id)}
                    aria-label="Delete flashcard"
                    className="px-2.5 py-1.5 rounded-full text-ink-muted hover:text-status-error hover:bg-status-error-bg font-label text-label-md transition-colors"
                  >
                    ✕
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <div className="my-auto text-center py-10 space-y-2 animate-fade-up">
              <p className="font-title text-title-sm text-status-success">
                {filterMode === "due"
                  ? "✓ All due reviews complete for now!"
                  : "✓ All cards mastered"}
              </p>
              <button
                type="button"
                onClick={() => setFilterMode("all")}
                className="font-label text-label-md text-sage hover:underline"
              >
                Review all {cards.length} cards
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
