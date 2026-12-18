"use client";

import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";
import type { ClaimVerdict, DocumentRecord, SourceFocusSpan } from "@/lib/types";
import { VERDICT_META, VerdictBadge } from "./VerdictBadge";

interface Props {
  documents: DocumentRecord[];
  activeSpan: SourceFocusSpan | null;
  activeClaim: ClaimVerdict | null;
  forcedDocId: string | null;
  onSelectDoc: (docId: string | null) => void;
  onSaveQuoteNote?: (title: string, content: string, docId?: string, quote?: string) => void;
  mobileBackLabel?: string;
  onMobileBack?: () => void;
}

interface HighlightRange {
  start: number;
  end: number;
  tone: string;
  quote: string;
}

const TONE_MARK: Record<string, string> = {
  blue: "bg-sage-soft text-ink px-1 py-0.5 rounded-sm",
  green: "bg-status-success-bg text-ink px-1 py-0.5 rounded-sm",
  orange: "bg-status-warning-bg text-ink px-1 py-0.5 rounded-sm",
  red: "bg-status-error-bg text-ink px-1 py-0.5 rounded-sm",
};

/** Remove raw Markdown punctuation for clean quote previews without altering stored offsets. */
function cleanQuotePreview(raw: string): string {
  return raw
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/^\s*[-*]\s+/gm, "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/__(.+?)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .trim();
}

/** Render a text slice with exact character-offset highlight overlap. */
function renderOffsetSlice(
  slice: string,
  absStart: number,
  highlight: HighlightRange | null,
  markRef: RefObject<HTMLElement | null>,
  markAttached: { current: boolean },
  keyPrefix: string
): ReactNode {
  if (!slice) return null;
  const absEnd = absStart + slice.length;
  if (!highlight || highlight.end <= absStart || highlight.start >= absEnd) {
    return slice;
  }

  const hStart = Math.max(0, highlight.start - absStart);
  const hEnd = Math.min(slice.length, highlight.end - absStart);
  const before = slice.slice(0, hStart);
  const mid = slice.slice(hStart, hEnd);
  const after = slice.slice(hEnd);

  const shouldAttachRef = !markAttached.current;
  if (shouldAttachRef) markAttached.current = true;

  return (
    <Fragment key={`${keyPrefix}-${absStart}`}>
      {before}
      <mark
        ref={shouldAttachRef ? markRef : undefined}
        className={`${TONE_MARK[highlight.tone] ?? TONE_MARK.blue} animate-mark-pulse`}
      >
        {mid}
      </mark>
      {after}
    </Fragment>
  );
}

/**
 * Render inline rich typography (**bold**, `code`, [MM:SS] timestamps) while hiding
 * raw Markdown symbols and preserving 100% exact character-offset highlighting.
 */
function renderInlineRich(
  lineText: string,
  lineAbsStart: number,
  highlight: HighlightRange | null,
  markRef: RefObject<HTMLElement | null>,
  markAttached: { current: boolean },
  lineKey: string
): ReactNode[] {
  // Match **bold**, __bold__, `code`, or [MM:SS] / [HH:MM:SS] timestamp chips
  const tokenRe = /(\*\*(.+?)\*\*|__(.+?)__|`([^`]+)`|\[(\d{1,2}:\d{2}(?::\d{2})?)\])/g;
  const nodes: ReactNode[] = [];
  let cursor = 0;
  let match: RegExpExecArray | null;
  let idx = 0;

  while ((match = tokenRe.exec(lineText)) !== null) {
    if (match.index > cursor) {
      nodes.push(
        <Fragment key={`${lineKey}-t-${idx++}`}>
          {renderOffsetSlice(
            lineText.slice(cursor, match.index),
            lineAbsStart + cursor,
            highlight,
            markRef,
            markAttached,
            `${lineKey}-p-${idx}`
          )}
        </Fragment>
      );
    }

    if (match[2] !== undefined || match[3] !== undefined) {
      const inner = match[2] ?? match[3];
      const innerAbsStart = lineAbsStart + match.index + 2;
      nodes.push(
        <strong key={`${lineKey}-b-${idx++}`} className="font-semibold text-ink">
          {renderOffsetSlice(
            inner,
            innerAbsStart,
            highlight,
            markRef,
            markAttached,
            `${lineKey}-bi-${idx}`
          )}
        </strong>
      );
    } else if (match[4] !== undefined) {
      const inner = match[4];
      const innerAbsStart = lineAbsStart + match.index + 1;
      nodes.push(
        <code
          key={`${lineKey}-c-${idx++}`}
          className="font-mono text-[12.5px] bg-surface border border-border rounded px-1 py-0.5 text-ink"
        >
          {renderOffsetSlice(
            inner,
            innerAbsStart,
            highlight,
            markRef,
            markAttached,
            `${lineKey}-ci-${idx}`
          )}
        </code>
      );
    } else if (match[5] !== undefined) {
      const ts = match[5];
      nodes.push(
        <span
          key={`${lineKey}-ts-${idx++}`}
          className="inline-block font-mono text-[11px] font-medium text-sage bg-sage-soft px-1.5 py-0.5 rounded-sm mr-1.5 align-baseline tabular-nums"
        >
          {ts}
        </span>
      );
    }

    cursor = match.index + match[0].length;
  }

  if (cursor < lineText.length) {
    nodes.push(
      <Fragment key={`${lineKey}-tail`}>
        {renderOffsetSlice(
          lineText.slice(cursor),
          lineAbsStart + cursor,
          highlight,
          markRef,
          markAttached,
          `${lineKey}-e`
        )}
      </Fragment>
    );
  }

  return nodes;
}

/** Render canonical_text cleanly without raw #, ##, **, --- symbols while keeping exact offsets. */
function renderEditorialDocument(
  text: string,
  highlight: HighlightRange | null,
  markRef: RefObject<HTMLElement | null>
): ReactNode[] {
  const blocks: ReactNode[] = [];
  const markAttached = { current: false };

  let cursor = 0;
  let lineIdx = 0;

  while (cursor <= text.length) {
    const nl = text.indexOf("\n", cursor);
    const lineEnd = nl === -1 ? text.length : nl;
    const rawLine = text.slice(cursor, lineEnd);
    const trimmed = rawLine.trim();
    const key = `ln-${lineIdx++}`;

    if (!trimmed) {
      // Collapse consecutive empty lines gracefully
      if (blocks.length > 0) {
        blocks.push(<div key={key} className="h-1.5" aria-hidden="true" />);
      }
    } else if (/^[-*_]{3,}$/.test(trimmed)) {
      blocks.push(<hr key={key} className="border-t border-border/80 my-3" />);
    } else if (/^Source:\s*(https?:\/\/\S+)$/i.test(trimmed)) {
      const urlMatch = trimmed.match(/^Source:\s*(https?:\/\/\S+)$/i);
      const url = urlMatch?.[1] ?? "";
      blocks.push(
        <p key={key} className="font-body text-[12px] text-ink-muted break-all pb-1">
          Source:{" "}
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-sage hover:underline"
          >
            {url}
          </a>
        </p>
      );
    } else {
      const headingMatch = rawLine.match(/^(\s*#{1,6}\s+)(.*)$/);
      const bulletMatch = rawLine.match(/^(\s*)([-*•]\s+)(.*)$/);

      if (headingMatch) {
        const prefixLen = headingMatch[1].length;
        const level = headingMatch[1].trim().length;
        const content = headingMatch[2];
        const cls =
          level === 1
            ? "font-title text-[19px] leading-snug font-semibold text-ink tracking-tight pt-1"
            : level === 2
            ? "font-title text-[15.5px] leading-snug font-semibold text-ink pt-3"
            : "font-title text-[14.5px] leading-snug font-semibold text-ink pt-2";
        blocks.push(
          <h3 key={key} className={cls}>
            {renderInlineRich(content, cursor + prefixLen, highlight, markRef, markAttached, key)}
          </h3>
        );
      } else if (bulletMatch) {
        const leadingSpaces = bulletMatch[1].length;
        const prefixLen = bulletMatch[1].length + bulletMatch[2].length;
        const content = bulletMatch[3];
        const isNested = leadingSpaces >= 2;
        blocks.push(
          <div
            key={key}
            className={`flex items-start gap-2.5 font-body text-body-md text-ink leading-[1.68] text-pretty ${
              isNested ? "pl-6" : "pl-1.5"
            }`}
          >
            <span
              className={`mt-[9px] rounded-full shrink-0 ${
                isNested ? "w-1 h-1 bg-ink-muted" : "w-1.5 h-1.5 bg-sage/75"
              }`}
              aria-hidden="true"
            />
            <span className="flex-1 min-w-0">
              {renderInlineRich(content, cursor + prefixLen, highlight, markRef, markAttached, key)}
            </span>
          </div>
        );
      } else {
        blocks.push(
          <p
            key={key}
            className="font-body text-body-md text-ink leading-[1.72] text-pretty"
          >
            {renderInlineRich(rawLine, cursor, highlight, markRef, markAttached, key)}
          </p>
        );
      }
    }

    if (nl === -1) break;
    cursor = nl + 1;
  }

  return blocks;
}

export function SourceReaderPane({
  documents,
  activeSpan,
  activeClaim,
  forcedDocId,
  onSelectDoc,
  onSaveQuoteNote,
  mobileBackLabel,
  onMobileBack,
}: Props) {
  const docsById = useMemo(
    () => new Map(documents.map((d) => [d.doc_id, d])),
    [documents]
  );

  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [savedToast, setSavedToast] = useState<boolean>(false);
  const markRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (forcedDocId) {
      setSelectedDocId(forcedDocId);
      return;
    }
    if (activeSpan) {
      setSelectedDocId(activeSpan.doc_id);
      return;
    }
    if (activeClaim) {
      const firstSpan =
        activeClaim.contradicting_spans[0] ?? activeClaim.supporting_spans[0];
      if (firstSpan) {
        setSelectedDocId(firstSpan.doc_id);
        return;
      }
    }
    if (documents.length > 0 && (!selectedDocId || !docsById.has(selectedDocId))) {
      setSelectedDocId(documents[0].doc_id);
    }
  }, [forcedDocId, activeSpan, activeClaim, documents, docsById, selectedDocId]);

  const activeDoc =
    (selectedDocId ? docsById.get(selectedDocId) : null) ?? documents[0] ?? null;

  const highlight = useMemo<HighlightRange | null>(() => {
    if (!activeDoc) return null;
    if (activeSpan && activeSpan.doc_id === activeDoc.doc_id) {
      return {
        start: activeSpan.start_char,
        end: activeSpan.end_char,
        tone: activeSpan.tone ?? "blue",
        quote: activeSpan.quote,
      };
    }
    if (activeClaim) {
      const contra = activeClaim.contradicting_spans.find(
        (s) => s.doc_id === activeDoc.doc_id
      );
      if (contra) {
        return {
          start: contra.start_char,
          end: contra.end_char,
          tone: "red",
          quote: contra.verbatim_quote,
        };
      }
      const sup = activeClaim.supporting_spans.find(
        (s) => s.doc_id === activeDoc.doc_id
      );
      if (sup) {
        return {
          start: sup.start_char,
          end: sup.end_char,
          tone: activeClaim.verdict === "SCOPE_DRIFT" ? "orange" : "green",
          quote: sup.verbatim_quote,
        };
      }
    }
    return null;
  }, [activeDoc, activeSpan, activeClaim]);

  useEffect(() => {
    if (markRef.current) {
      markRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [activeDoc?.doc_id, highlight?.start]);

  const showConflictCallout =
    activeClaim &&
    !activeSpan &&
    (activeClaim.verdict === "DISPUTED" ||
      activeClaim.verdict === "CONTRADICTED" ||
      activeClaim.verdict === "SCOPE_DRIFT");

  return (
    <section
      aria-label="Source Reader"
      className="flex-1 min-w-0 bg-card rounded-lg border border-border shadow-editorial flex flex-col overflow-hidden"
    >
      {/* Mobile Back Bar so students never feel stuck in Source Reader */}
      {onMobileBack && (
        <div className="lg:hidden px-4 py-2.5 bg-canvas border-b border-border flex items-center justify-between gap-2 shrink-0">
          <button
            type="button"
            onClick={onMobileBack}
            className="inline-flex items-center gap-1.5 font-label text-[13px] text-sage active:opacity-70 transition-opacity"
          >
            <span>←</span>
            <span>Back to {mobileBackLabel ?? "Study"}</span>
          </button>
          <span className="font-label text-[11px] uppercase tracking-[0.06em] text-ink-muted">
            Source Proof
          </span>
        </div>
      )}

      {/* Top Bar: Document Tabs + Save Note Button */}
      <div className="px-4 sm:px-6 pt-2 bg-surface border-b border-border flex items-center justify-between gap-3 shrink-0">
        <div
          role="tablist"
          aria-label="Source documents"
          className="flex items-center gap-4 sm:gap-5 overflow-x-auto no-scrollbar"
        >
          {documents.length === 0 ? (
            <span className="py-2 font-label text-label-md text-ink-muted">
              Source Reader
            </span>
          ) : (
            documents.map((doc) => {
              const isSelected = activeDoc?.doc_id === doc.doc_id;
              return (
                <button
                  key={doc.doc_id}
                  role="tab"
                  aria-selected={isSelected}
                  type="button"
                  onClick={() => {
                    onSelectDoc(doc.doc_id);
                    setSelectedDocId(doc.doc_id);
                  }}
                  className={`px-0.5 py-2 border-b-2 font-label text-label-md whitespace-nowrap transition-colors duration-state-change ${
                    isSelected
                      ? "border-sage text-ink"
                      : "border-transparent text-ink-secondary hover:text-ink"
                  }`}
                >
                  {doc.title}
                </button>
              );
            })
          )}
        </div>

        {onSaveQuoteNote && activeDoc && (highlight || activeClaim) && (
          <button
            type="button"
            onClick={() => {
              const title = activeDoc.title;
              const content =
                activeClaim?.claim.text ??
                (highlight?.quote ? cleanQuotePreview(highlight.quote) : "");
              if (!content) return;
              onSaveQuoteNote(title, content, activeDoc.doc_id, highlight?.quote);
              setSavedToast(true);
              setTimeout(() => setSavedToast(false), 1400);
            }}
            className={`mb-1.5 px-3 py-1 rounded-full border font-label text-label-md shrink-0 transition-colors duration-state-change ${
              savedToast
                ? "bg-status-success-bg border-status-success/35 text-status-success"
                : "bg-card border-border text-sage hover:bg-sage-soft"
            }`}
          >
            {savedToast ? "✓ Saved" : "+ Save Note"}
          </button>
        )}
      </div>

      {/* Study Alert Banner ONLY when sources conflict or miss context */}
      {showConflictCallout && activeClaim && (
        <div
          key={activeClaim.claim.claim_id}
          className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-border bg-surface/65 space-y-3 shrink-0 animate-fade-up"
        >
          <div className="flex items-center gap-2.5">
            <VerdictBadge verdict={activeClaim.verdict} />
            <span className="font-title text-title-sm text-ink">
              {VERDICT_META[activeClaim.verdict].heading}
            </span>
          </div>

          {(activeClaim.supporting_spans[0] || activeClaim.contradicting_spans[0]) && (
            <div
              className={`grid gap-3 ${
                activeClaim.supporting_spans[0] && activeClaim.contradicting_spans[0]
                  ? "grid-cols-1 sm:grid-cols-2"
                  : "grid-cols-1"
              }`}
            >
              {activeClaim.supporting_spans[0] && (
                <button
                  type="button"
                  onClick={() => {
                    onSelectDoc(activeClaim.supporting_spans[0].doc_id);
                    setSelectedDocId(activeClaim.supporting_spans[0].doc_id);
                  }}
                  className="text-left rounded-md border border-status-success/25 bg-status-success-bg/75 p-3 transition-colors hover:border-status-success/50"
                >
                  <span className="block font-label text-[11px] text-status-success">
                    {activeClaim.verdict === "SCOPE_DRIFT" ? "Missing Context" : "Supports"} ·{" "}
                    {activeClaim.supporting_spans[0].doc_title}
                  </span>
                  <p className="mt-1 font-body text-body-sm text-ink line-clamp-2">
                    &ldquo;{cleanQuotePreview(activeClaim.supporting_spans[0].verbatim_quote)}&rdquo;
                  </p>
                </button>
              )}
              {activeClaim.contradicting_spans[0] && (
                <button
                  type="button"
                  onClick={() => {
                    onSelectDoc(activeClaim.contradicting_spans[0].doc_id);
                    setSelectedDocId(activeClaim.contradicting_spans[0].doc_id);
                  }}
                  className="text-left rounded-md border border-status-error/25 bg-status-error-bg/75 p-3 transition-colors hover:border-status-error/50"
                >
                  <span className="block font-label text-[11px] text-status-error">
                    Disagrees · {activeClaim.contradicting_spans[0].doc_title}
                  </span>
                  <p className="mt-1 font-body text-body-sm text-ink line-clamp-2">
                    &ldquo;{cleanQuotePreview(activeClaim.contradicting_spans[0].verbatim_quote)}&rdquo;
                  </p>
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {/* Editorial Book-Like Reading Surface (clean rich typography, zero raw Markdown symbols) */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-7 py-5 sm:py-7 bg-card">
        {activeDoc ? (
          <div
            key={`${activeDoc.doc_id}:${highlight?.start ?? "doc"}`}
            className="max-w-prose space-y-2 animate-fade-up"
          >
            {renderEditorialDocument(activeDoc.canonical_text, highlight, markRef)}
          </div>
        ) : (
          <div className="h-full flex flex-col items-center justify-center text-center px-6 space-y-2">
            <p className="font-title text-title-sm text-ink">Source Reader</p>
            <p className="font-body text-body-sm text-ink-secondary max-w-xs">
              Uploaded PDFs and lecture notes appear here. Selecting any answer, quiz explanation, or flashcard highlights the exact source passage.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
