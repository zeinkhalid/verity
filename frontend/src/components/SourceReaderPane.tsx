"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { ClaimVerdict, DocumentRecord, SourceFocusSpan } from "@/lib/types";
import { VERDICT_META, VerdictBadge } from "./VerdictBadge";

interface Props {
  documents: DocumentRecord[];
  activeSpan: SourceFocusSpan | null;
  activeClaim: ClaimVerdict | null;
  forcedDocId: string | null;
  onSelectDoc: (docId: string | null) => void;
  onSaveQuoteNote?: (title: string, content: string, docId?: string, quote?: string) => void;
}

const TONE_MARK: Record<string, string> = {
  blue: "bg-sage-soft text-ink px-1 py-0.5 rounded-sm",
  green: "bg-status-success-bg text-ink px-1 py-0.5 rounded-sm",
  orange: "bg-status-warning-bg text-ink px-1 py-0.5 rounded-sm",
  red: "bg-status-error-bg text-ink px-1 py-0.5 rounded-sm",
};

export function SourceReaderPane({
  documents,
  activeSpan,
  activeClaim,
  forcedDocId,
  onSelectDoc,
  onSaveQuoteNote,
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

  const highlight = useMemo<{ start: number; end: number; tone: string; quote: string } | null>(() => {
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
      {/* Top Bar: Document Tabs + Save Note Button */}
      <div className="px-6 pt-2 bg-surface border-b border-border flex items-center justify-between gap-4 shrink-0">
        <div
          role="tablist"
          aria-label="Source documents"
          className="flex items-center gap-5 overflow-x-auto"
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
              const content = activeClaim?.claim.text ?? highlight?.quote ?? "";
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
          className="px-6 py-4 border-b border-border bg-surface/65 space-y-3 shrink-0 animate-fade-up"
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
                    &ldquo;{activeClaim.supporting_spans[0].verbatim_quote}&rdquo;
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
                    &ldquo;{activeClaim.contradicting_spans[0].verbatim_quote}&rdquo;
                  </p>
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {/* Editorial Book-Like Reading Surface */}
      <div className="flex-1 overflow-y-auto px-7 py-7 bg-card">
        {activeDoc ? (
          <div
            key={`${activeDoc.doc_id}:${highlight?.start ?? "doc"}`}
            className="max-w-prose space-y-4 animate-fade-up"
          >
            <div className="whitespace-pre-wrap font-body text-body-md text-ink leading-[1.7] text-pretty">
              {highlight ? (
                <>
                  <span>{activeDoc.canonical_text.slice(0, highlight.start)}</span>
                  <mark
                    ref={markRef}
                    className={`${TONE_MARK[highlight.tone] ?? TONE_MARK.blue} animate-mark-pulse`}
                  >
                    {activeDoc.canonical_text.slice(highlight.start, highlight.end)}
                  </mark>
                  <span>{activeDoc.canonical_text.slice(highlight.end)}</span>
                </>
              ) : (
                <span>{activeDoc.canonical_text}</span>
              )}
            </div>
          </div>
        ) : (
          <div className="h-full flex flex-col items-center justify-center text-center px-6 space-y-2 animate-fade-up">
            <p className="font-title text-title-md text-ink">
              Source Reader
            </p>
            <p className="font-body text-body-sm text-ink-secondary max-w-xs leading-relaxed">
              Uploaded PDFs and lecture notes appear here. Selecting any answer, quiz explanation, or flashcard highlights the exact source passage.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
