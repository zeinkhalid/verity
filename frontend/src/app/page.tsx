"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  DEMO_PACK_CATALOG,
  checkBackendHealth,
  createLiveNote,
  deleteLiveNote,
  listLiveNotes,
  loadEvalReport,
  loadLiveDemoPack,
  loadStaticReplayBundle,
  runLiveAuditDraft,
  runLiveQA,
  runLiveStudyReviewer,
  uploadLiveDocument,
} from "@/lib/api";
import type {
  AuditRunArtifact,
  ClaimVerdict,
  DocumentRecord,
  EvalReport,
  NoteRecord,
  ReplayBundle,
  RunMode,
  VerdictLabel,
  WorkspaceRecord,
} from "@/lib/types";
import { EvidenceInspector } from "@/components/EvidenceInspector";
import { EvalScorecard } from "@/components/EvalScorecard";
import { VERDICT_META, VerdictBadge } from "@/components/VerdictBadge";

const DOC_ICON_TONES = [
  "bg-ios-blue-tint text-ios-blue",
  "bg-ios-green-tint text-ios-green",
  "bg-ios-red-tint text-ios-red",
  "bg-ios-orange-tint text-ios-orange",
];

function formatCharCount(chars: number): string {
  const approxPages = Math.max(1, Math.round(chars / 1800));
  return `${chars.toLocaleString()} chars · ~${approxPages}p`;
}

export default function VerityHomePage() {
  const [view, setView] = useState<"workspace" | "benchmarks">("workspace");
  const [backendOnline, setBackendOnline] = useState<boolean>(false);

  const [selectedPackId, setSelectedPackId] = useState<string>("sleep_memory_study");
  const [demoMenuOpen, setDemoMenuOpen] = useState<boolean>(false);
  const [mode, setMode] = useState<RunMode>("draft_audit");

  const [workspace, setWorkspace] = useState<WorkspaceRecord | null>(null);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [notes, setNotes] = useState<NoteRecord[]>([]);
  const [replayCache, setReplayCache] = useState<ReplayBundle | null>(null);

  const [questionText, setQuestionText] = useState<string>("");
  const [draftText, setDraftText] = useState<string>("");
  const [reviewerTopic, setReviewerTopic] = useState<string>("");
  const [activeRun, setActiveRun] = useState<AuditRunArtifact | null>(null);
  const [selectedClaimId, setSelectedClaimId] = useState<string | null>(null);
  const [forcedDocId, setForcedDocId] = useState<string | null>(null);

  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [running, setRunning] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    let mounted = true;
    async function bootstrap() {
      const health = await checkBackendHealth();
      if (!mounted) return;
      setBackendOnline(health.online);

      try {
        const report = await loadEvalReport(health.online);
        if (mounted) setEvalReport(report);
      } catch {
        // Non-fatal
      }

      await selectPack("sleep_memory_study", health.online, "draft_audit", mounted);
    }
    bootstrap();
    return () => {
      mounted = false;
    };
  }, []);

  function pickInitialClaimId(run: AuditRunArtifact): string | null {
    const interesting =
      run.claims.find((c) => c.verdict === "DISPUTED") ??
      run.claims.find((c) => c.verdict === "CONTRADICTED") ??
      run.claims.find((c) => c.verdict === "SCOPE_DRIFT") ??
      run.claims[0];
    return interesting?.claim.claim_id ?? null;
  }

  function getReplayRunForMode(bundle: ReplayBundle, targetMode: RunMode): AuditRunArtifact {
    if (targetMode === "draft_audit") return bundle.draft_audit_run;
    if (targetMode === "reviewer" && bundle.reviewer_run) return bundle.reviewer_run;
    return bundle.qa_run;
  }

  async function selectPack(
    packId: string,
    useLive: boolean,
    targetMode: RunMode = mode,
    mounted = true
  ) {
    setLoading(true);
    setErrorMsg(null);
    setSelectedPackId(packId);
    setDemoMenuOpen(false);
    setForcedDocId(null);
    setMode(targetMode);

    try {
      const replay = await loadStaticReplayBundle(packId);
      if (!mounted) return;
      setReplayCache(replay);

      if (useLive) {
        const live = await loadLiveDemoPack(packId);
        if (!mounted) return;
        setWorkspace(live.workspace);
        setDocuments(live.documents);
        setQuestionText(live.sample_qa_question);
        setDraftText(live.sample_flawed_ai_draft);
        setNotes(await listLiveNotes(live.workspace.workspace_id));

        const run =
          targetMode === "draft_audit"
            ? await runLiveAuditDraft(
                live.workspace.workspace_id,
                live.sample_flawed_ai_draft
              )
            : targetMode === "reviewer"
            ? await runLiveStudyReviewer(live.workspace.workspace_id)
            : await runLiveQA(live.workspace.workspace_id, live.sample_qa_question);
        if (!mounted) return;
        setActiveRun(run);
        setSelectedClaimId(pickInitialClaimId(run));
      } else {
        setWorkspace(replay.workspace);
        setDocuments(replay.documents);
        setQuestionText(replay.sample_qa_question);
        setDraftText(replay.sample_flawed_ai_draft);
        setNotes([]);
        const run = getReplayRunForMode(replay, targetMode);
        setActiveRun(run);
        setSelectedClaimId(pickInitialClaimId(run));
      }
    } catch (err) {
      if (mounted) {
        setErrorMsg(err instanceof Error ? err.message : "Failed to load demo pack.");
      }
    } finally {
      if (mounted) setLoading(false);
    }
  }

  async function handleModeSwitch(nextMode: RunMode) {
    setView("workspace");
    setMode(nextMode);
    setForcedDocId(null);

    if (!backendOnline && replayCache) {
      const run = getReplayRunForMode(replayCache, nextMode);
      setActiveRun(run);
      setSelectedClaimId(pickInitialClaimId(run));
      return;
    }

    if (backendOnline && workspace) {
      setRunning(true);
      setErrorMsg(null);
      try {
        const run =
          nextMode === "draft_audit"
            ? await runLiveAuditDraft(workspace.workspace_id, draftText)
            : nextMode === "reviewer"
            ? await runLiveStudyReviewer(workspace.workspace_id, reviewerTopic)
            : await runLiveQA(workspace.workspace_id, questionText);
        setActiveRun(run);
        setSelectedClaimId(pickInitialClaimId(run));
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Verification run failed.");
      } finally {
        setRunning(false);
      }
    }
  }

  async function handleRunSubmit() {
    if (!backendOnline || !workspace) return;
    setRunning(true);
    setErrorMsg(null);
    setForcedDocId(null);
    try {
      let run: AuditRunArtifact;
      if (mode === "draft_audit") {
        if (!draftText.trim()) return;
        run = await runLiveAuditDraft(workspace.workspace_id, draftText.trim());
      } else if (mode === "reviewer") {
        run = await runLiveStudyReviewer(workspace.workspace_id, reviewerTopic);
      } else {
        if (!questionText.trim()) return;
        run = await runLiveQA(workspace.workspace_id, questionText.trim());
      }
      setActiveRun(run);
      setSelectedClaimId(pickInitialClaimId(run));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Verification run failed.");
    } finally {
      setRunning(false);
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !workspace || !backendOnline) return;
    setErrorMsg(null);
    try {
      const doc = await uploadLiveDocument(workspace.workspace_id, file);
      setDocuments((prev) => [doc, ...prev]);
      setForcedDocId(doc.doc_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "File upload failed.");
    } finally {
      e.target.value = "";
    }
  }

  async function handlePinClaim(
    cv: ClaimVerdict,
    quote?: string,
    docId?: string
  ) {
    const title = VERDICT_META[cv.verdict].pillLabel;
    const content = cv.claim.text;
    if (backendOnline && workspace) {
      try {
        const saved = await createLiveNote(workspace.workspace_id, {
          title,
          content,
          claim_id: cv.claim.claim_id,
          doc_id: docId ?? null,
          quote: quote ?? null,
        });
        setNotes((prev) => [saved, ...prev]);
      } catch {
        setErrorMsg("Could not save pinned note.");
      }
    } else {
      // Static replay mode: keep pinned notes smoothly in local session state
      const localNote: NoteRecord = {
        note_id: `local_${Date.now()}`,
        workspace_id: workspace?.workspace_id ?? selectedPackId,
        title,
        content,
        claim_id: cv.claim.claim_id,
        doc_id: docId ?? null,
        quote: quote ?? null,
        created_at: new Date().toISOString(),
      };
      setNotes((prev) => [localNote, ...prev]);
    }
  }

  async function handleDeleteNote(noteId: string) {
    setNotes((prev) => prev.filter((n) => n.note_id !== noteId));
    if (backendOnline && workspace && !noteId.startsWith("local_")) {
      await deleteLiveNote(workspace.workspace_id, noteId);
    }
  }

  const selectedClaim = useMemo(() => {
    if (!activeRun) return null;
    return (
      activeRun.claims.find((c) => c.claim.claim_id === selectedClaimId) ??
      activeRun.claims[0] ??
      null
    );
  }, [activeRun, selectedClaimId]);

  const activePackMeta = useMemo(
    () => DEMO_PACK_CATALOG.find((p) => p.pack_id === selectedPackId),
    [selectedPackId]
  );

  const summaryFooter = useMemo(() => {
    if (!activeRun || activeRun.claims.length === 0) return "";
    const counts: Record<VerdictLabel, number> = {
      SUPPORTED: 0,
      DISPUTED: 0,
      SCOPE_DRIFT: 0,
      CONTRADICTED: 0,
      UNSUPPORTED: 0,
    };
    for (const c of activeRun.claims) {
      counts[c.verdict] += 1;
    }
    const order: VerdictLabel[] = [
      "SUPPORTED",
      "DISPUTED",
      "SCOPE_DRIFT",
      "CONTRADICTED",
      "UNSUPPORTED",
    ];
    const parts = order
      .filter((k) => counts[k] > 0)
      .map((k) => `${counts[k]} ${VERDICT_META[k].shortLabel}`);
    return `${parts.join(" · ")} — Click any badge to inspect proof.`;
  }, [activeRun]);

  const referencedDocIds = useMemo(() => {
    const ids = new Set<string>();
    if (!selectedClaim) return ids;
    for (const s of selectedClaim.supporting_spans) ids.add(s.doc_id);
    for (const c of selectedClaim.contradicting_spans) ids.add(c.doc_id);
    return ids;
  }, [selectedClaim]);

  return (
    <div className="h-screen flex flex-col overflow-hidden bg-light-surface text-light-on-surface">
      {/* FROSTED TOP BAR */}
      <header className="sticky top-0 z-30 h-14 shrink-0 bg-light-surface-panel/80 backdrop-blur-md border-b border-light-outline px-gutter-xl flex items-center justify-between gap-gutter-md">
        <div className="flex items-center gap-gutter-md min-w-0">
          <button
            type="button"
            onClick={() => setView("workspace")}
            className="flex items-center gap-gutter-sm text-light-on-surface shrink-0"
          >
            <span
              className="w-8 h-8 rounded bg-ios-blue text-light-surface-panel flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <svg className="w-4 h-4" viewBox="0 0 24 24" fill="currentColor">
                <path d="M12 2L4 5.5V11.5C4 16.8 7.4 21.6 12 23C16.6 21.6 20 16.8 20 11.5V5.5L12 2ZM10.6 16.2L7.2 12.8L8.6 11.4L10.6 13.4L15.4 8.6L16.8 10L10.6 16.2Z" />
              </svg>
            </span>
            <span className="font-title text-title-md text-light-on-surface">
              VERITY
            </span>
          </button>
          <span className="h-4 w-px bg-light-outline-strong shrink-0" aria-hidden="true" />
          <span className="font-body text-body-sm text-light-on-surface-muted truncate">
            {activePackMeta?.name ?? workspace?.name ?? "Study Workspace"}
          </span>
        </div>

        {/* Center: Sleek iOS Segmented Control (Ask Sources | Study Reviewer | Check Draft) */}
        <div
          role="tablist"
          aria-label="Study workspace mode"
          className="inline-flex items-center p-1 rounded-full bg-light-surface-subtle shrink-0"
        >
          {(
            [
              { id: "qa", label: "Ask Sources" },
              { id: "reviewer", label: "Study Reviewer" },
              { id: "draft_audit", label: "Check Draft" },
            ] as { id: RunMode; label: string }[]
          ).map((tab) => {
            const active = view === "workspace" && mode === tab.id;
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={active}
                type="button"
                onClick={() => handleModeSwitch(tab.id)}
                className={`inline-flex items-center gap-gutter-xs px-gutter-md py-1 rounded-full font-label text-label-md transition-colors duration-state-change ${
                  active
                    ? "bg-light-surface-panel text-light-on-surface shadow-sm"
                    : "text-light-on-surface-muted hover:text-light-on-surface"
                }`}
              >
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* Right: Demo Packs Dropdown + Benchmarks */}
        <div className="flex items-center gap-gutter-sm shrink-0 relative">
          <div className="relative">
            <button
              type="button"
              onClick={() => setDemoMenuOpen((o) => !o)}
              className="inline-flex items-center gap-gutter-xs px-gutter-md py-1.5 rounded-full text-light-on-surface-muted hover:text-light-on-surface hover:bg-light-surface transition-colors duration-state-change"
            >
              <span className="font-label text-label-md">Demo Packs</span>
              <svg className="w-3.5 h-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M4 6L8 10L12 6"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>

            {demoMenuOpen && (
              <div className="absolute right-0 mt-2 w-72 bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_8px_28px_rgba(0,0,0,0.10)] p-1.5 z-40">
                {DEMO_PACK_CATALOG.map((pack) => {
                  const isCurrent = pack.pack_id === selectedPackId;
                  return (
                    <button
                      key={pack.pack_id}
                      type="button"
                      onClick={() => {
                        setView("workspace");
                        selectPack(pack.pack_id, backendOnline, mode);
                      }}
                      className={`w-full text-left rounded-md px-gutter-md py-gutter-sm transition-colors duration-state-change ${
                        isCurrent
                          ? "bg-ios-blue-tint text-ios-blue-text"
                          : "hover:bg-light-surface text-light-on-surface"
                      }`}
                    >
                      <div className="font-label text-label-md">{pack.name}</div>
                      <div className="font-body text-[11px] text-light-on-surface-muted mt-0.5 line-clamp-2">
                        {pack.description}
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => setView((v) => (v === "benchmarks" ? "workspace" : "benchmarks"))}
            className={`inline-flex items-center gap-gutter-xs px-gutter-md py-1.5 rounded-full border transition-colors duration-state-change ${
              view === "benchmarks"
                ? "bg-ios-blue-tint border-ios-blue/30 text-ios-blue-text"
                : "bg-light-surface border-light-outline text-light-on-surface hover:bg-light-surface-subtle"
            }`}
          >
            <svg
              className="w-3.5 h-3.5 text-ios-blue"
              viewBox="0 0 24 24"
              fill="currentColor"
              aria-hidden="true"
            >
              <path d="M5 9.2h3V19H5V9.2zM10.6 5h2.8v14h-2.8V5zm5.6 8H19v6h-2.8v-6z" />
            </svg>
            <span className="font-label text-label-md">Benchmarks</span>
          </button>
        </div>
      </header>

      {/* BODY */}
      {view === "benchmarks" ? (
        <main className="flex-1 p-gutter-xl overflow-y-auto">
          <EvalScorecard report={evalReport} />
        </main>
      ) : (
        <main className="flex-1 flex flex-col lg:flex-row min-h-0 p-gutter-lg gap-gutter-lg overflow-hidden">
          {/* 1. LEFT SIDEBAR (230px, Sources + Second Brain Notes) */}
          <aside className="w-full lg:w-[230px] shrink-0 flex flex-col justify-between gap-gutter-md overflow-y-auto">
            <div className="flex flex-col gap-gutter-md">
              {/* MY SOURCES */}
              <div className="flex flex-col gap-gutter-sm">
                <div className="flex items-center justify-between px-gutter-xs">
                  <h2 className="font-label text-label-md text-light-on-surface-muted uppercase tracking-wider">
                    MY SOURCES ({documents.length})
                  </h2>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".md,.txt,.pdf"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      if (backendOnline) {
                        fileInputRef.current?.click();
                      } else {
                        setErrorMsg(
                          "Viewing Static Interactive Replay. Start FastAPI on localhost:8000 to upload custom MD/TXT/PDF files."
                        );
                      }
                    }}
                    className="inline-flex items-center gap-gutter-xs text-ios-blue-text hover:opacity-80 transition-opacity duration-state-change"
                  >
                    <svg
                      className="w-4 h-4 text-ios-blue"
                      viewBox="0 0 24 24"
                      fill="currentColor"
                      aria-hidden="true"
                    >
                      <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm5 11h-4v4h-2v-4H7v-2h4V7h2v4h4v2z" />
                    </svg>
                    <span className="font-label text-label-md">Add File</span>
                  </button>
                </div>

                <div className="bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] divide-y divide-light-outline overflow-hidden">
                  {documents.map((doc, idx) => {
                    const isReferenced = referencedDocIds.has(doc.doc_id);
                    const isForced = forcedDocId === doc.doc_id;
                    const iconTone = DOC_ICON_TONES[idx % DOC_ICON_TONES.length];
                    return (
                      <button
                        key={doc.doc_id}
                        type="button"
                        onClick={() => setForcedDocId(doc.doc_id)}
                        className={`w-full text-left px-gutter-md py-gutter-md transition-colors duration-state-change flex items-start gap-gutter-sm ${
                          isForced || isReferenced
                            ? "bg-ios-indigo-tint/40 hover:bg-ios-indigo-tint/60"
                            : "hover:bg-light-surface"
                        }`}
                      >
                        <span
                          className={`w-7 h-7 rounded-sm flex items-center justify-center shrink-0 mt-0.5 ${iconTone}`}
                          aria-hidden="true"
                        >
                          <svg className="w-4 h-4" viewBox="0 0 24 24" fill="currentColor">
                            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6zm-1 7V3.5L18.5 9H13z" />
                          </svg>
                        </span>
                        <span className="min-w-0 flex-1 flex flex-col">
                          <span className="font-label text-label-md text-light-on-surface leading-snug">
                            {doc.title}
                          </span>
                          <span className="font-mono text-[11px] text-light-on-surface-muted tabular-nums">
                            {formatCharCount(doc.canonical_text.length)}
                          </span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* SECOND BRAIN PINNED NOTES */}
              <div className="flex flex-col gap-gutter-sm">
                <div className="flex items-center justify-between px-gutter-xs">
                  <h2 className="font-label text-label-md text-light-on-surface-muted uppercase tracking-wider">
                    PINNED NOTES ({notes.length})
                  </h2>
                </div>
                <div className="bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] p-gutter-md">
                  {notes.length === 0 ? (
                    <p className="font-body text-[12px] text-light-on-surface-muted text-pretty">
                      Click <strong>+ Pin Note</strong> on any verified claim to save study takeaways here.
                    </p>
                  ) : (
                    <div className="divide-y divide-light-outline -my-gutter-xs">
                      {notes.map((n) => (
                        <div key={n.note_id} className="py-gutter-sm space-y-1">
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-label text-[11px] text-ios-blue-text truncate">
                              {n.title}
                            </span>
                            <button
                              type="button"
                              onClick={() => handleDeleteNote(n.note_id)}
                              className="text-[11px] text-light-on-surface-muted hover:text-ios-red-text"
                              aria-label="Remove note"
                            >
                              ✕
                            </button>
                          </div>
                          <p className="font-body text-[12px] text-light-on-surface line-clamp-2">
                            {n.content}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>

            <div className="px-gutter-xs flex items-center gap-1.5 font-mono text-[11px] text-light-on-surface-muted">
              <span
                className={`w-2 h-2 rounded-full ${
                  backendOnline ? "bg-ios-green" : "bg-ios-blue"
                }`}
              />
              <span>
                {backendOnline ? "Live Local Engine" : "Interactive Replay"}
              </span>
            </div>
          </aside>

          {/* 2. CENTER PANE (45% width, floating white card) */}
          <section
            aria-label="Study Verification Pane"
            className="w-full lg:w-[45%] shrink-0 bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] flex flex-col min-w-0 overflow-hidden"
          >
            <div className="flex-1 overflow-y-auto p-gutter-xl flex flex-col gap-gutter-lg">
              {mode === "qa" && (
                <div className="flex justify-end">
                  <div className="max-w-[88%] bg-light-surface rounded-lg px-gutter-lg py-gutter-md">
                    <p className="font-body text-body-md text-light-on-surface text-pretty">
                      {questionText}
                    </p>
                  </div>
                </div>
              )}

              {mode === "draft_audit" && (
                <div className="flex justify-end">
                  <div className="max-w-[92%] bg-light-surface rounded-lg px-gutter-lg py-gutter-md">
                    <div className="font-label text-[11px] uppercase tracking-wider text-light-on-surface-muted mb-1">
                      Checked AI Draft
                    </div>
                    <p className="font-body text-body-sm text-light-on-surface-muted text-pretty line-clamp-3">
                      {draftText}
                    </p>
                  </div>
                </div>
              )}

              {activeRun?.abstention_triggered && (
                <div className="rounded-md bg-ios-orange-tint/80 border border-ios-orange/30 px-gutter-md py-gutter-sm font-body text-body-sm text-ios-orange-text">
                  <strong>Study Caution (Abstention Triggered):</strong> Over 50% of
                  claims here are contradicted or unsupported by your sources.
                </div>
              )}

              {errorMsg && (
                <div className="rounded-md bg-ios-red-tint border border-ios-red/30 px-gutter-md py-gutter-sm font-body text-body-sm text-ios-red-text">
                  {errorMsg}
                </div>
              )}

              <article className="flex flex-col gap-gutter-md">
                <div className="flex items-center justify-between gap-gutter-sm">
                  <div className="flex items-center gap-gutter-sm">
                    <span
                      className="w-6 h-6 rounded-full bg-ios-blue-tint text-ios-blue flex items-center justify-center shrink-0"
                      aria-hidden="true"
                    >
                      <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="currentColor">
                        <path d="M12 2L4 5.5V11.5C4 16.8 7.4 21.6 12 23C16.6 21.6 20 16.8 20 11.5V5.5L12 2ZM10.6 16.2L7.2 12.8L8.6 11.4L10.6 13.4L15.4 8.6L16.8 10L10.6 16.2Z" />
                      </svg>
                    </span>
                    <span className="font-title text-title-sm text-light-on-surface">
                      {mode === "qa"
                        ? "VERITY Answer"
                        : mode === "reviewer"
                        ? "Verified Study Reviewer"
                        : "Draft Fact-Check"}
                    </span>
                  </div>
                  {activeRun && (
                    <span className="font-mono text-[11px] text-light-on-surface-muted tabular-nums">
                      {activeRun.summary_metrics.latency_ms} ms
                    </span>
                  )}
                </div>

                {loading || running ? (
                  <div className="py-10 text-center font-body text-body-sm text-light-on-surface-muted">
                    Verifying every claim against your sources...
                  </div>
                ) : activeRun && activeRun.claims.length > 0 ? (
                  <div className="flex flex-col gap-gutter-md text-light-on-surface">
                    {activeRun.claims.map((cv) => {
                      const isSelected =
                        selectedClaim?.claim.claim_id === cv.claim.claim_id;
                      const meta = VERDICT_META[cv.verdict];
                      return (
                        <div
                          key={cv.claim.claim_id}
                          onClick={() => {
                            setForcedDocId(null);
                            setSelectedClaimId(cv.claim.claim_id);
                          }}
                          className={`cursor-pointer font-body text-body-md leading-relaxed text-pretty rounded px-gutter-md py-gutter-sm -mx-gutter-md transition-colors duration-state-change ${
                            isSelected
                              ? meta.sentenceHighlightClass
                              : "hover:bg-light-surface/70"
                          }`}
                        >
                          <span>{cv.claim.text}</span>{" "}
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setForcedDocId(null);
                              setSelectedClaimId(cv.claim.claim_id);
                            }}
                            className="inline-flex align-middle ml-1 hover:opacity-85 transition-opacity duration-state-change"
                          >
                            <VerdictBadge verdict={cv.verdict} active={isSelected} />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <p className="font-body text-body-sm text-light-on-surface-muted">
                    No verifiable claims extracted yet.
                  </p>
                )}

                {summaryFooter && (
                  <p className="font-body text-body-sm text-light-on-surface-muted pt-gutter-sm border-t border-light-outline">
                    {summaryFooter}
                  </p>
                )}
              </article>
            </div>

            {/* Bottom Floating iOS Input Bar */}
            <div className="p-gutter-lg border-t border-light-outline bg-light-surface-panel shrink-0">
              {mode === "draft_audit" ? (
                <div className="flex items-end gap-gutter-sm bg-light-surface border border-light-outline rounded-lg pl-gutter-md pr-2 py-2 focus-within:border-ios-blue transition-colors duration-state-change">
                  <textarea
                    rows={2}
                    value={draftText}
                    onChange={(e) => setDraftText(e.target.value)}
                    readOnly={!backendOnline}
                    placeholder="Paste a ChatGPT or NotebookLM summary to verify..."
                    aria-label="Draft text to audit"
                    className="flex-1 bg-transparent border-0 p-0 font-body text-body-sm text-light-on-surface placeholder:text-light-on-surface-muted focus:ring-0 focus:outline-none resize-none"
                  />
                  <button
                    type="button"
                    disabled={!backendOnline || running}
                    onClick={handleRunSubmit}
                    className="px-gutter-md py-1.5 rounded-full bg-ios-blue text-light-surface-panel font-label text-label-md shrink-0 hover:opacity-90 disabled:opacity-40 transition-opacity duration-state-change"
                  >
                    Check
                  </button>
                </div>
              ) : (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleRunSubmit();
                  }}
                  className="flex items-center gap-gutter-sm bg-light-surface border border-light-outline rounded-full pl-gutter-lg pr-1.5 py-1.5 focus-within:border-ios-blue transition-colors duration-state-change"
                >
                  <input
                    type="text"
                    value={mode === "qa" ? questionText : reviewerTopic}
                    onChange={(e) =>
                      mode === "qa"
                        ? setQuestionText(e.target.value)
                        : setReviewerTopic(e.target.value)
                    }
                    readOnly={!backendOnline}
                    placeholder={
                      mode === "qa"
                        ? "Ask about your sources..."
                        : "Optional topic to focus your study reviewer (or leave blank for all)..."
                    }
                    className="flex-1 bg-transparent border-0 p-0 font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-muted focus:ring-0 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={!backendOnline || running}
                    aria-label={mode === "qa" ? "Send question" : "Generate reviewer"}
                    className="w-8 h-8 rounded-full bg-ios-blue text-light-surface-panel flex items-center justify-center shrink-0 hover:opacity-90 disabled:opacity-40 transition-opacity duration-state-change"
                  >
                    <svg className="w-4 h-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                      <path
                        d="M8 13V3M8 3L3.5 7.5M8 3L12.5 7.5"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  </button>
                </form>
              )}
            </div>
          </section>

          {/* 3. RIGHT PANE — PROOF & SOURCE READER */}
          <EvidenceInspector
            claimVerdict={selectedClaim}
            documents={documents}
            forcedDocId={forcedDocId}
            onSelectDoc={setForcedDocId}
            onPinClaim={handlePinClaim}
          />
        </main>
      )}
    </div>
  );
}
