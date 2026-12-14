"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { ClaimVerdict, DocumentRecord, EvidenceLink } from "@/lib/types";
import { VERDICT_META, VerdictBadge } from "./VerdictBadge";

interface Props {
  claimVerdict: ClaimVerdict | null;
  documents: DocumentRecord[];
  forcedDocId: string | null;
  onSelectDoc: (docId: string | null) => void;
  onPinClaim?: (claimVerdict: ClaimVerdict, quote?: string, docId?: string) => void;
}

interface TaggedLink {
  link: EvidenceLink;
  role: "supporting" | "contradicting";
}

export function EvidenceInspector({
  claimVerdict,
  documents,
  forcedDocId,
  onSelectDoc,
  onPinClaim,
}: Props) {
  const docsById = useMemo(
    () => new Map(documents.map((d) => [d.doc_id, d])),
    [documents]
  );

  const taggedLinks = useMemo<TaggedLink[]>(() => {
    if (!claimVerdict) return [];
    const list: TaggedLink[] = [
      ...claimVerdict.supporting_spans.map((link) => ({
        link,
        role: "supporting" as const,
      })),
      ...claimVerdict.contradicting_spans.map((link) => ({
        link,
        role: "contradicting" as const,
      })),
    ];
    return list;
  }, [claimVerdict]);

  // Unique documents referenced by this claim (plus any manually opened doc from left sidebar)
  const readerTabs = useMemo(() => {
    const seen = new Set<string>();
    const tabs: { doc: DocumentRecord; primaryLink: TaggedLink | null }[] = [];

    // Prioritize contradicting doc first if DISPUTED or CONTRADICTED, else supporting first
    const orderedLinks =
      claimVerdict?.verdict === "DISPUTED" || claimVerdict?.verdict === "CONTRADICTED"
        ? [
            ...taggedLinks.filter((t) => t.role === "contradicting"),
            ...taggedLinks.filter((t) => t.role === "supporting"),
          ]
        : taggedLinks;

    for (const item of orderedLinks) {
      if (seen.has(item.link.doc_id)) continue;
      const doc = docsById.get(item.link.doc_id);
      if (doc) {
        seen.add(doc.doc_id);
        tabs.push({ doc, primaryLink: item });
      }
    }

    if (forcedDocId && !seen.has(forcedDocId)) {
      const doc = docsById.get(forcedDocId);
      if (doc) {
        seen.add(doc.doc_id);
        tabs.unshift({ doc, primaryLink: null });
      }
    }

    if (tabs.length === 0 && documents.length > 0) {
      tabs.push({ doc: documents[0], primaryLink: null });
    }
    return tabs;
  }, [claimVerdict, taggedLinks, docsById, forcedDocId, documents]);

  const [activeDocId, setActiveDocId] = useState<string | null>(null);
  const [showTechDetails, setShowTechDetails] = useState<boolean>(false);
  const [justPinned, setJustPinned] = useState<boolean>(false);
  const markRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (forcedDocId) {
      setActiveDocId(forcedDocId);
      return;
    }
    if (readerTabs.length > 0) {
      setActiveDocId(readerTabs[0].doc.doc_id);
    } else {
      setActiveDocId(null);
    }
  }, [claimVerdict, forcedDocId, readerTabs]);

  const activeTab = useMemo(() => {
    return (
      readerTabs.find((t) => t.doc.doc_id === activeDocId) ?? readerTabs[0] ?? null
    );
  }, [readerTabs, activeDocId]);

  useEffect(() => {
    if (markRef.current) {
      markRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [activeTab?.doc.doc_id, activeTab?.primaryLink?.link.start_char]);

  const meta = claimVerdict ? VERDICT_META[claimVerdict.verdict] : null;

  // Build up to 2 side-by-side quote cards matching the reference design
  const proofCards = useMemo<TaggedLink[]>(() => {
    if (!claimVerdict) return [];
    const cards: TaggedLink[] = [];
    if (claimVerdict.supporting_spans[0]) {
      cards.push({ link: claimVerdict.supporting_spans[0], role: "supporting" });
    }
    if (claimVerdict.contradicting_spans[0]) {
      cards.push({ link: claimVerdict.contradicting_spans[0], role: "contradicting" });
    }
    // If only one side exists and has a second span from another doc, show it too
    if (cards.length === 1 && claimVerdict.supporting_spans[1]) {
      cards.push({ link: claimVerdict.supporting_spans[1], role: "supporting" });
    } else if (cards.length === 1 && claimVerdict.contradicting_spans[1]) {
      cards.push({ link: claimVerdict.contradicting_spans[1], role: "contradicting" });
    }
    return cards;
  }, [claimVerdict]);

  const activeLink = activeTab?.primaryLink?.link ?? null;
  const activeRole = activeTab?.primaryLink?.role ?? "supporting";
  const activeDoc = activeTab?.doc ?? null;

  const markClass =
    activeRole === "contradicting"
      ? "bg-ios-red-tint text-light-on-surface px-1 py-0.5 rounded-sm"
      : claimVerdict?.verdict === "SCOPE_DRIFT"
      ? "bg-ios-orange-tint text-light-on-surface px-1 py-0.5 rounded-sm"
      : "bg-ios-green-tint text-light-on-surface px-1 py-0.5 rounded-sm";

  const sliceVerified =
    activeDoc && activeLink
      ? activeDoc.canonical_text.slice(activeLink.start_char, activeLink.end_char) ===
        activeLink.verbatim_quote
      : false;

  return (
    <section
      aria-label="Proof and Source Reader"
      className="flex-1 min-w-0 bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] flex flex-col overflow-hidden"
    >
      {/* Top Proof Section */}
      <div className="p-gutter-xl border-b border-light-outline flex flex-col gap-gutter-md shrink-0">
        {claimVerdict && meta ? (
          <div
            key={claimVerdict.claim.claim_id}
            className="flex flex-col gap-gutter-md animate-fade-up"
          >
            <header className="flex flex-wrap items-center justify-between gap-gutter-sm">
              <div className="flex items-center gap-gutter-sm">
                <VerdictBadge verdict={claimVerdict.verdict} />
                <h2 className="font-title text-title-md text-light-on-surface">
                  {meta.heading}
                </h2>
              </div>
              {onPinClaim && (
                <button
                  type="button"
                  onClick={() => {
                    onPinClaim(
                      claimVerdict,
                      activeLink?.verbatim_quote,
                      activeLink?.doc_id
                    );
                    setJustPinned(true);
                    setTimeout(() => setJustPinned(false), 1400);
                  }}
                  className={`inline-flex items-center gap-1 px-gutter-sm py-1 rounded-full border font-label text-label-md transition-all duration-200 ease-spring active:scale-[0.95] ${
                    justPinned
                      ? "bg-ios-green-tint border-ios-green/40 text-ios-green-text"
                      : "bg-light-surface border-light-outline text-ios-blue-text hover:bg-ios-blue-tint"
                  }`}
                >
                  <span>{justPinned ? "✓ Pinned" : "+ Pin Note"}</span>
                </button>
              )}
            </header>

            {proofCards.length > 0 ? (
              <div
                className={`grid gap-gutter-md items-stretch ${
                  proofCards.length > 1 ? "grid-cols-1 sm:grid-cols-2" : "grid-cols-1"
                }`}
              >
                {proofCards.map(({ link, role }, idx) => {
                  const isContra = role === "contradicting";
                  const isScopeDrift =
                    !isContra && claimVerdict.verdict === "SCOPE_DRIFT";
                  const cardTone = isContra
                    ? "bg-ios-red-tint/70 border-ios-red/25 hover:border-ios-red/50"
                    : isScopeDrift
                    ? "bg-ios-orange-tint/70 border-ios-orange/25 hover:border-ios-orange/50"
                    : "bg-ios-green-tint/70 border-ios-green/25 hover:border-ios-green/50";
                  const labelTone = isContra
                    ? "text-ios-red-text"
                    : isScopeDrift
                    ? "text-ios-orange-text"
                    : "text-ios-green-text";
                  const roleLabel = isContra
                    ? "Disagrees"
                    : isScopeDrift
                    ? "Missing Context"
                    : "Supports";

                  return (
                    <button
                      key={`${role}:${link.span_id}:${link.start_char}`}
                      type="button"
                      style={{ animationDelay: `${idx * 60}ms` }}
                      onClick={() => {
                        onSelectDoc(null);
                        setActiveDocId(link.doc_id);
                      }}
                      className={`h-full text-left border rounded-md p-gutter-md flex flex-col gap-gutter-xs transition-all duration-200 ease-spring hover:-translate-y-0.5 hover:shadow-sm active:scale-[0.985] animate-fade-up ${cardTone}`}
                    >
                      <span className={`font-label text-label-md ${labelTone}`}>
                        {roleLabel} · {link.doc_title}
                      </span>
                      <p className="font-excerpt text-excerpt-sm text-light-on-surface text-pretty line-clamp-3">
                        &ldquo;{link.verbatim_quote}&rdquo;
                      </p>
                    </button>
                  );
                })}
              </div>
            ) : (
              <div className="bg-light-surface border border-light-outline rounded-md p-gutter-md">
                <p className="font-body text-body-sm text-light-on-surface-muted">
                  {claimVerdict.explanation}
                </p>
              </div>
            )}

            {/* Show deterministic qualifier/scope note concisely if present */}
            {claimVerdict.verdict === "SCOPE_DRIFT" && (
              <p className="font-body text-body-sm text-ios-orange-text">
                {claimVerdict.explanation}
              </p>
            )}
          </div>
        ) : (
          <div className="py-2">
            <h2 className="font-title text-title-md text-light-on-surface">
              Source Proof &amp; Reader
            </h2>
            <p className="mt-1 font-body text-body-sm text-light-on-surface-muted">
              Click any inline trust badge in the center pane to inspect verbatim proof.
            </p>
          </div>
        )}
      </div>

      {/* Clean Source Document Reader */}
      <div className="flex-1 min-h-0 flex flex-col">
        <div className="px-gutter-xl pt-gutter-sm bg-light-surface border-b border-light-outline flex items-center justify-between gap-gutter-md shrink-0 overflow-x-auto">
          <div role="tablist" aria-label="Source document reader" className="flex items-center gap-gutter-md">
            {readerTabs.map(({ doc }) => {
              const isSelected = activeDoc?.doc_id === doc.doc_id;
              return (
                <button
                  key={doc.doc_id}
                  role="tab"
                  aria-selected={isSelected}
                  type="button"
                  onClick={() => {
                    onSelectDoc(null);
                    setActiveDocId(doc.doc_id);
                  }}
                  className={`px-gutter-sm py-gutter-sm border-b-2 font-label text-label-md whitespace-nowrap transition-colors duration-state-change ${
                    isSelected
                      ? "border-ios-blue text-light-on-surface"
                      : "border-transparent text-light-on-surface-muted hover:text-light-on-surface"
                  }`}
                >
                  {doc.title}
                </button>
              );
            })}
          </div>
          {activeLink && (
            <span className="font-mono text-mono-sm text-light-on-surface-muted tabular-nums pb-gutter-sm shrink-0">
              chars {activeLink.start_char}:{activeLink.end_char}
            </span>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-gutter-xl bg-light-surface-panel">
          {activeDoc ? (
            <div
              key={`${activeDoc.doc_id}:${activeLink?.start_char ?? "full"}`}
              className="max-w-prose space-y-gutter-md animate-fade-up"
            >
              <div className="whitespace-pre-wrap font-excerpt text-excerpt-md text-light-on-surface leading-relaxed text-pretty">
                {activeLink ? (
                  <>
                    <span>{activeDoc.canonical_text.slice(0, activeLink.start_char)}</span>
                    <mark
                      ref={markRef}
                      className={`${markClass} animate-mark-pulse`}
                    >
                      {activeDoc.canonical_text.slice(
                        activeLink.start_char,
                        activeLink.end_char
                      )}
                    </mark>
                    <span>{activeDoc.canonical_text.slice(activeLink.end_char)}</span>
                  </>
                ) : (
                  <span>{activeDoc.canonical_text}</span>
                )}
              </div>
            </div>
          ) : (
            <p className="font-body text-body-sm text-light-on-surface-muted">
              No source document loaded.
            </p>
          )}
        </div>

        {/* Smooth Accordion Disclosure Row at Very Bottom */}
        <div className="border-t border-light-outline bg-light-surface px-gutter-xl py-gutter-sm shrink-0">
          <button
            type="button"
            aria-expanded={showTechDetails}
            onClick={() => setShowTechDetails((prev) => !prev)}
            className="w-full flex items-center justify-between text-left text-light-on-surface-muted hover:text-light-on-surface transition-colors duration-200"
          >
            <span className="inline-flex items-center gap-1.5 font-mono text-mono-sm">
              <span
                className={`inline-block transition-transform duration-200 ease-spring ${
                  showTechDetails ? "rotate-90" : "rotate-0"
                }`}
              >
                ▸
              </span>
              Technical verification details (NLI &amp; offsets)
            </span>
            {claimVerdict && (
              <span className="font-mono text-mono-sm text-light-on-surface-muted tabular-nums">
                {claimVerdict.decision_source} · {Math.round(claimVerdict.confidence * 100)}%
              </span>
            )}
          </button>

          <div
            className={`grid transition-[grid-template-rows,opacity] duration-300 ease-spring ${
              showTechDetails ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
            }`}
          >
            <div className="overflow-hidden">
              {claimVerdict && (
                <div className="pt-gutter-sm space-y-1.5 font-mono text-mono-sm text-light-on-surface-muted tabular-nums">
                  {taggedLinks.length > 0 ? (
                    taggedLinks.map(({ link, role }) => (
                      <div
                        key={`${role}:${link.span_id}`}
                        className="flex flex-wrap items-center gap-x-3 gap-y-1"
                      >
                        <span
                          className={
                            role === "contradicting"
                              ? "text-ios-red-text"
                              : "text-ios-green-text"
                          }
                        >
                          {role === "contradicting" ? "Contra" : "Entail"}{" "}
                          {link.nli_scores
                            ? (role === "contradicting"
                                ? link.nli_scores.contradiction
                                : link.nli_scores.entailment
                              ).toFixed(2)
                            : "n/a"}
                        </span>
                        <span>
                          [{link.doc_title} · {link.start_char}:{link.end_char} · ch:
                          {link.retrieval_channel}]
                        </span>
                        {link.deterministic_flags.notes.length > 0 && (
                          <span className="text-ios-orange-text">
                            ({link.deterministic_flags.notes.join(" ")})
                          </span>
                        )}
                      </div>
                    ))
                  ) : (
                    <div>No spans met retrieval/offset criteria.</div>
                  )}
                  {activeLink && (
                    <div
                      className={
                        sliceVerified ? "text-ios-green-text" : "text-ios-red-text"
                      }
                    >
                      {sliceVerified
                        ? `✓ Exact offset verified: canonical_text[${activeLink.start_char}:${activeLink.end_char}] === verbatim`
                        : "✕ Offset verification failed"}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
