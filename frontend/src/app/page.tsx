"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  DISPLAY_API_TARGET,
  FORCED_REPLAY_MODE,
  checkBackendHealth,
  createLiveNote,
  createLiveWorkspace,
  deleteLiveDocument,
  deleteLiveFlashcard,
  deleteLiveNote,
  deleteLiveWorkspace,
  explainLiveConcept,
  fetchCurrentUser,
  generateLiveFlashcards,
  generateLiveQuiz,
  generateLiveStudyGuide,
  gradeLiveFeynman,
  ingestLiveTextDocument,
  ingestLiveUrlDocument,
  listLiveDocuments,
  listLiveFlashcards,
  listLiveNotes,
  listLiveQuizzes,
  listLiveRuns,
  listLiveWorkspaces,
  loadLiveDemoPack,
  loadStaticReplayBundle,
  logoutUser,
  rateLiveFlashcard,
  runLiveQA,
  runLiveStudyReviewer,
  updateLiveFlashcard,
  uploadLiveDocument,
} from "@/lib/api";
import type {
  AuditRunArtifact,
  ClaimVerdict,
  ConceptExplainResponse,
  DocumentRecord,
  FeynmanGradeResponse,
  FlashcardCoverage,
  FlashcardRecord,
  NoteRecord,
  QuizSet,
  SourceFocusSpan,
  SourceType,
  SpacedRating,
  StudyGuideResponse,
  UserPublic,
  WorkspaceRecord,
} from "@/lib/types";
import { AuthScreen } from "@/components/AuthScreen";
import { FeynmanPane } from "@/components/FeynmanPane";
import { FlashcardsPane } from "@/components/FlashcardsPane";
import { LandingPage } from "@/components/LandingPage";
import { PracticeQuizPane } from "@/components/PracticeQuizPane";
import { SourceReaderPane } from "@/components/SourceReaderPane";
import { StudySheetPane, type StudySheetSubMode } from "@/components/StudySheetPane";
import { VERDICT_META, VerdictBadge } from "@/components/VerdictBadge";
import { VeritySplash } from "@/components/VeritySplash";
import { VerityWordmark } from "@/components/VerityWordmark";
import { WritingStudioView } from "@/components/WritingStudioPane";

type StudyTab = "ask" | "quiz" | "flashcards" | "reviewer" | "writing";

const STUDY_TABS: { id: StudyTab; label: string; shortLabel: string }[] = [
  { id: "ask", label: "Ask Notes", shortLabel: "Ask" },
  { id: "quiz", label: "Practice Quiz", shortLabel: "Quiz" },
  { id: "flashcards", label: "Flashcards", shortLabel: "Cards" },
  { id: "reviewer", label: "Study Sheet", shortLabel: "Guide" },
  { id: "writing", label: "Writing", shortLabel: "Write" },
];

const EXAM_QUICK_PROMPTS: { label: string; prompt: string }[] = [
  {
    label: "Most likely on exam",
    prompt:
      "What are the highest-yield exam concepts, definitions, mechanisms, and exact numbers I must memorize from these readings?",
  },
  {
    label: "Find reading conflicts",
    prompt:
      "Where do my sources disagree or give different conditions/exceptions, and what explains the difference?",
  },
  {
    label: "Explain like I'm 5",
    prompt:
      "Explain the hardest concepts and cause-and-effect mechanisms in these readings as if I were five years old, using simple everyday analogies while staying accurate to the sources.",
  },
  {
    label: "Key thresholds & rules",
    prompt:
      "List every critical number, timeframe, rule, and boundary condition from my readings so I don't mix them up on the exam.",
  },
];

function TabIcon({ id, active }: { id: StudyTab; active: boolean }) {
  const cls = `w-3.5 h-3.5 shrink-0 transition-colors duration-state-change ${
    active ? "text-sage" : "text-ink-muted"
  }`;

  switch (id) {
    case "ask":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "quiz":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <path d="m9 12 2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "flashcards":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <rect x="4" y="6" width="16" height="13" rx="2" />
          <path d="M8 3h8" strokeLinecap="round" />
        </svg>
      );
    case "reviewer":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M14 2v6h6M8 13h8M8 17h5" strokeLinecap="round" />
        </svg>
      );
    case "writing":
      return (
        <svg className={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path d="M12 20h9M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
  }
}

const ACCEPTED_FILE_TYPES =
  ".pdf,.pptx,.docx,.md,.txt,.csv,.mp3,.wav,.m4a,.aac,.ogg,.flac,.mp4,.mov,.webm,.mkv,.avi,.mpeg,.png,.jpg,.jpeg,.webp";

const SOURCE_TYPE_BADGE: Record<SourceType, string> = {
  pdf: "PDF",
  pptx: "PPT",
  docx: "DOC",
  md: "MD",
  txt: "TXT",
  csv: "CSV",
  audio: "AUDIO",
  video: "VIDEO",
  image: "IMG",
  youtube: "YT",
  web: "WEB",
};

function formatDocMeta(chars: number, sourceType: SourceType): string {
  const approxPages = Math.max(1, Math.round(chars / 1800));
  if (sourceType === "pptx") {
    return `${approxPages} ${approxPages === 1 ? "slide" : "slides"}`;
  }
  if (sourceType === "audio" || sourceType === "video" || sourceType === "youtube") {
    return "Transcript";
  }
  if (sourceType === "image") {
    return "Extracted notes";
  }
  return `${approxPages} ${approxPages === 1 ? "page" : "pages"}`;
}

export default function VerityStudyWorkspace() {
  const [backendOnline, setBackendOnline] = useState<boolean>(false);
  const [authChecked, setAuthChecked] = useState<boolean>(false);
  const [introReady, setIntroReady] = useState<boolean>(false);
  const [splashHidden, setSplashHidden] = useState<boolean>(false);
  const [currentUser, setCurrentUser] = useState<UserPublic | null>(null);

  const [activeTab, setActiveTab] = useState<StudyTab>("ask");
  const [quizSubMode, setQuizSubMode] = useState<"mcq" | "feynman">("mcq");
  const [studySheetSubMode, setStudySheetSubMode] = useState<StudySheetSubMode>("guided");
  const [mobilePane, setMobilePane] = useState<"sources" | "study" | "reader">("study");
  const [workspaces, setWorkspaces] = useState<WorkspaceRecord[]>([]);
  const [workspace, setWorkspace] = useState<WorkspaceRecord | null>(null);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [notes, setNotes] = useState<NoteRecord[]>([]);

  // Per-tab study state
  const [questionText, setQuestionText] = useState<string>("");
  const [reviewerTopic, setReviewerTopic] = useState<string>("");
  const [qaRuns, setQaRuns] = useState<AuditRunArtifact[]>([]);
  const [reviewerRun, setReviewerRun] = useState<AuditRunArtifact | null>(null);
  const [studyGuide, setStudyGuide] = useState<StudyGuideResponse | null>(null);
  const [guideLoading, setGuideLoading] = useState<boolean>(false);
  const [conceptResult, setConceptResult] = useState<ConceptExplainResponse | null>(null);
  const [conceptLoading, setConceptLoading] = useState<boolean>(false);
  const [conceptQuerySeed, setConceptQuerySeed] = useState<string>("");
  const [activeQuiz, setActiveQuiz] = useState<QuizSet | null>(null);
  const [feynmanResult, setFeynmanResult] = useState<FeynmanGradeResponse | null>(null);
  const [flashcards, setFlashcards] = useState<FlashcardRecord[]>([]);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  // Right-pane Source Reader sync
  const [selectedClaim, setSelectedClaim] = useState<ClaimVerdict | null>(null);
  const [activeSpan, setActiveSpan] = useState<SourceFocusSpan | null>(null);
  const [forcedDocId, setForcedDocId] = useState<string | null>(null);

  // Inline creation forms
  const [creatingNotebook, setCreatingNotebook] = useState<boolean>(false);
  const [newNotebookName, setNewNotebookName] = useState<string>("");
  const [pasteModalOpen, setPasteModalOpen] = useState<boolean>(false);
  const [pasteTitle, setPasteTitle] = useState<string>("");
  const [pasteContent, setPasteContent] = useState<string>("");
  const [urlModalOpen, setUrlModalOpen] = useState<boolean>(false);
  const [urlInput, setUrlInput] = useState<string>("");
  const [urlTitle, setUrlTitle] = useState<string>("");
  const [ingestingStatus, setIngestingStatus] = useState<string | null>(null);
  const [signOutModalOpen, setSignOutModalOpen] = useState<boolean>(false);
  const [signedOutView, setSignedOutView] = useState<"landing" | "auth">("landing");
  const [authInitialMode, setAuthInitialMode] = useState<"login" | "register">("login");
  const [viewSwitching, setViewSwitching] = useState<boolean>(false);
  const [authCurtain, setAuthCurtain] = useState<{
    phase: "idle" | "entering" | "fading";
    label: string;
  }>({ phase: "idle", label: "" });

  function transitionSignedOutView(nextView: "landing" | "auth", mode?: "login" | "register") {
    setViewSwitching(true);
    setTimeout(() => {
      if (mode) setAuthInitialMode(mode);
      setSignedOutView(nextView);
      window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
      requestAnimationFrame(() => setViewSwitching(false));
    }, 200);
  }

  const [loading, setLoading] = useState<boolean>(true);
  const [busyTab, setBusyTab] = useState<StudyTab | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  async function openLiveWorkspace(ws: WorkspaceRecord, mounted = true) {
    setLoading(true);
    setErrorMsg(null);
    setSelectedClaim(null);
    setActiveSpan(null);
    setForcedDocId(null);
    setQuestionText("");
    setReviewerTopic("");
    setFeynmanResult(null);
    setStudyGuide(null);
    setConceptResult(null);
    setConceptQuerySeed("");

    try {
      const [docs, wsNotes, runs, quizzes, cards] = await Promise.all([
        listLiveDocuments(ws.workspace_id),
        listLiveNotes(ws.workspace_id),
        listLiveRuns(ws.workspace_id),
        listLiveQuizzes(ws.workspace_id),
        listLiveFlashcards(ws.workspace_id),
      ]);
      if (!mounted) return;
      setWorkspace(ws);
      setDocuments(docs);
      setNotes(wsNotes);
      setActiveQuiz(quizzes[0] ?? null);
      setFlashcards(cards);

      const qaHistory = runs.filter((r) => r.mode === "qa").reverse();
      const latestRev = runs.find((r) => r.mode === "reviewer") ?? null;
      setQaRuns(qaHistory);
      setReviewerRun(latestRev);
    } catch (err) {
      if (mounted) {
        setErrorMsg(err instanceof Error ? err.message : "Failed to load notebook.");
      }
    } finally {
      if (mounted) setLoading(false);
    }
  }

  async function loadUserWorkspaces(mounted = true) {
    setLoading(true);
    setErrorMsg(null);
    try {
      let existing = await listLiveWorkspaces();
      if (!mounted) return;
      if (existing.length === 0) {
        const blank = await createLiveWorkspace("My First Class");
        existing = [blank];
      }
      if (!mounted) return;
      setWorkspaces(existing);
      await openLiveWorkspace(existing[0], mounted);
    } catch (err) {
      if (mounted) {
        setErrorMsg(err instanceof Error ? err.message : "Could not load notebooks.");
        setLoading(false);
      }
    }
  }

  useEffect(() => {
    const introTimer = setTimeout(() => setIntroReady(true), 1350);
    return () => clearTimeout(introTimer);
  }, []);

  const splashExiting = authChecked && introReady;

  useEffect(() => {
    if (!splashExiting) return;
    const hideTimer = setTimeout(() => setSplashHidden(true), 520);
    return () => clearTimeout(hideTimer);
  }, [splashExiting]);

  useEffect(() => {
    let mounted = true;
    async function bootstrap() {
      const health = await checkBackendHealth();
      if (!mounted) return;
      setBackendOnline(health.online);

      if (health.online) {
        const me = await fetchCurrentUser();
        if (!mounted) return;
        setCurrentUser(me);
        setAuthChecked(true);
        if (me) {
          await loadUserWorkspaces(mounted);
        } else {
          setLoading(false);
        }
      } else if (FORCED_REPLAY_MODE) {
        setAuthChecked(true);
        try {
          const replay = await loadStaticReplayBundle("sleep_memory_study");
          if (!mounted) return;
          setWorkspace(replay.workspace);
          setDocuments(replay.documents);
          setQaRuns(replay.qa_run ? [replay.qa_run] : []);
          setReviewerRun(replay.reviewer_run ?? null);
        } finally {
          if (mounted) setLoading(false);
        }
      } else {
        setAuthChecked(true);
        setLoading(false);
      }
    }
    bootstrap();
    return () => {
      mounted = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleAuthenticated(user: UserPublic) {
    const first = user.name?.trim().split(" ")[0];
    setAuthCurtain({
      phase: "entering",
      label: first ? `Welcome back, ${first}` : "Preparing your workspace",
    });
    setCurrentUser(user);
    // Load notebooks in parallel with a minimum serene dwell so the handoff never flashes or spikes
    await Promise.all([
      loadUserWorkspaces(true),
      new Promise((resolve) => setTimeout(resolve, 760)),
    ]);
    setAuthCurtain((prev) => ({ ...prev, phase: "fading" }));
    setTimeout(() => {
      setAuthCurtain({ phase: "idle", label: "" });
    }, 680);
  }

  async function handleSignOut() {
    setSignOutModalOpen(false);
    setAuthCurtain({ phase: "entering", label: "Signing you out safely..." });
    // Let the calm curtain cover the workspace before clearing state so there is zero snap
    await new Promise((resolve) => setTimeout(resolve, 520));
    logoutUser();
    setCurrentUser(null);
    setWorkspaces([]);
    setWorkspace(null);
    setDocuments([]);
    setNotes([]);
    setQaRuns([]);
    setReviewerRun(null);
    setStudyGuide(null);
    setConceptResult(null);
    setConceptQuerySeed("");
    setActiveQuiz(null);
    setFeynmanResult(null);
    setFlashcards([]);
    setSelectedClaim(null);
    setActiveSpan(null);
    setForcedDocId(null);
    setErrorMsg(null);
    setSignedOutView("auth");
    setAuthInitialMode("login");
    await new Promise((resolve) => setTimeout(resolve, 260));
    setAuthCurtain((prev) => ({ ...prev, phase: "fading" }));
    setTimeout(() => {
      setAuthCurtain({ phase: "idle", label: "" });
    }, 680);
  }

  async function handleCreateNotebook(e: React.FormEvent) {
    e.preventDefault();
    const name = newNotebookName.trim();
    if (!name || !backendOnline) return;
    setErrorMsg(null);
    try {
      const created = await createLiveWorkspace(name);
      setWorkspaces((prev) => [created, ...prev]);
      setNewNotebookName("");
      setCreatingNotebook(false);
      await openLiveWorkspace(created);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create notebook.");
    }
  }

  async function handleDeleteNotebook(wsId: string) {
    if (!backendOnline) return;
    setErrorMsg(null);
    try {
      await deleteLiveWorkspace(wsId);
      const remaining = workspaces.filter((w) => w.workspace_id !== wsId);
      if (remaining.length === 0) {
        const blank = await createLiveWorkspace("My First Class");
        setWorkspaces([blank]);
        await openLiveWorkspace(blank);
      } else {
        setWorkspaces(remaining);
        if (workspace?.workspace_id === wsId) {
          await openLiveWorkspace(remaining[0]);
        }
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to delete notebook.");
    }
  }

  async function handleLoadSampleClass() {
    if (!backendOnline) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const loaded = await loadLiveDemoPack("sleep_memory_study");
      const refreshed = await listLiveWorkspaces();
      setWorkspaces(refreshed);
      await openLiveWorkspace(loaded.workspace);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load sample class.");
      setLoading(false);
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !workspace || !backendOnline) return;
    setErrorMsg(null);
    const lower = file.name.toLowerCase();
    const isMedia = /\.(mp3|wav|m4a|aac|ogg|flac|mp4|mov|webm|mkv|avi|mpeg|png|jpg|jpeg|webp)$/.test(
      lower
    );
    setIngestingStatus(
      isMedia
        ? `Transcribing ${file.name}...`
        : `Extracting text from ${file.name}...`
    );
    try {
      const doc = await uploadLiveDocument(workspace.workspace_id, file);
      setDocuments((prev) => [doc, ...prev.filter((d) => d.doc_id !== doc.doc_id)]);
      setForcedDocId(doc.doc_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "File upload failed.");
    } finally {
      setIngestingStatus(null);
      e.target.value = "";
    }
  }

  async function handleUrlSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!workspace || !backendOnline) return;
    const rawUrl = urlInput.trim();
    if (!rawUrl) return;
    setErrorMsg(null);
    const isYoutube = /youtu\.be|youtube\.com/i.test(rawUrl);
    setIngestingStatus(
      isYoutube
        ? "Transcribing YouTube video..."
        : "Importing webpage content..."
    );
    try {
      const doc = await ingestLiveUrlDocument(workspace.workspace_id, rawUrl, urlTitle);
      setDocuments((prev) => [doc, ...prev.filter((d) => d.doc_id !== doc.doc_id)]);
      setUrlInput("");
      setUrlTitle("");
      setUrlModalOpen(false);
      setForcedDocId(doc.doc_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to import URL.");
    } finally {
      setIngestingStatus(null);
    }
  }

  async function handlePasteSourceSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!workspace || !backendOnline) return;
    const title = pasteTitle.trim() || `Class Notes ${documents.length + 1}.md`;
    const content = pasteContent.trim();
    if (!content) return;
    setErrorMsg(null);
    try {
      const doc = await ingestLiveTextDocument(workspace.workspace_id, title, content);
      setDocuments((prev) => [doc, ...prev.filter((d) => d.doc_id !== doc.doc_id)]);
      setPasteTitle("");
      setPasteContent("");
      setPasteModalOpen(false);
      setForcedDocId(doc.doc_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save notes.");
    }
  }

  async function handleDeleteDocument(docId: string) {
    if (!workspace || !backendOnline) return;
    setErrorMsg(null);
    try {
      await deleteLiveDocument(workspace.workspace_id, docId);
      setDocuments((prev) => prev.filter((d) => d.doc_id !== docId));
      if (forcedDocId === docId) setForcedDocId(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to remove source.");
    }
  }

  // === Study Actions ===

  async function askQuestionText(rawPrompt: string) {
    const trimmed = rawPrompt.trim();
    if (!backendOnline || !workspace || !trimmed || busyTab !== null) return;
    setBusyTab("ask");
    setErrorMsg(null);
    setActiveSpan(null);
    setForcedDocId(null);
    setQuestionText("");
    try {
      const run = await runLiveQA(workspace.workspace_id, trimmed);
      setQaRuns((prev) => [...prev, run]);
      setSelectedClaim(run.claims[0] ?? null);
      requestAnimationFrame(() => {
        chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not answer question.");
    } finally {
      setBusyTab(null);
    }
  }

  async function handleAskSubmit(e: React.FormEvent) {
    e.preventDefault();
    await askQuestionText(questionText);
  }

  async function handleGenerateReviewer(e?: React.FormEvent) {
    e?.preventDefault();
    if (!backendOnline || !workspace) return;
    setBusyTab("reviewer");
    setErrorMsg(null);
    setActiveSpan(null);
    setForcedDocId(null);
    try {
      const run = await runLiveStudyReviewer(workspace.workspace_id, reviewerTopic);
      setReviewerRun(run);
      setSelectedClaim(run.claims[0] ?? null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not build study sheet.");
    } finally {
      setBusyTab(null);
    }
  }

  async function handleGenerateQuiz(topic: string, numQuestions = 5) {
    if (!backendOnline || !workspace) return;
    setBusyTab("quiz");
    setErrorMsg(null);
    try {
      const quiz = await generateLiveQuiz(workspace.workspace_id, topic, numQuestions);
      setActiveQuiz(quiz);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not generate quiz.");
    } finally {
      setBusyTab(null);
    }
  }

  async function handleGradeFeynman(topic: string, explanation: string) {
    if (!backendOnline || !workspace) return;
    setBusyTab("quiz");
    setErrorMsg(null);
    try {
      const graded = await gradeLiveFeynman(workspace.workspace_id, topic, explanation);
      setFeynmanResult(graded);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not grade explanation.");
    } finally {
      setBusyTab(null);
    }
  }

  async function handleGenerateStudyGuide(topic: string, maxLessons: number) {
    if (!backendOnline || !workspace) return;
    setGuideLoading(true);
    setErrorMsg(null);
    try {
      const guide = await generateLiveStudyGuide(
        workspace.workspace_id,
        topic,
        maxLessons
      );
      setStudyGuide(guide);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not build guided lessons."
      );
    } finally {
      setGuideLoading(false);
    }
  }

  async function handleExplainConcept(concept: string) {
    const clean = concept.trim();
    if (!backendOnline || !workspace || clean.length < 2) return;
    setConceptLoading(true);
    setErrorMsg(null);
    try {
      const explained = await explainLiveConcept(workspace.workspace_id, clean);
      setConceptResult(explained);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not explain concept."
      );
    } finally {
      setConceptLoading(false);
    }
  }

  function jumpToExplainConcept(concept: string) {
    const clean = concept.trim().slice(0, 220);
    if (!clean) return;
    setActiveTab("reviewer");
    setStudySheetSubMode("eli5");
    setMobilePane("study");
    setConceptQuerySeed(clean);
    void handleExplainConcept(clean);
  }

  async function handleGenerateFlashcards(
    topic: string,
    numCards = 20,
    coverage: FlashcardCoverage = "standard"
  ) {
    if (!backendOnline || !workspace) return;
    setBusyTab("flashcards");
    setErrorMsg(null);
    try {
      const created = await generateLiveFlashcards(
        workspace.workspace_id,
        topic,
        numCards,
        coverage
      );
      setFlashcards((prev) => [...created, ...prev]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not generate flashcards.");
    } finally {
      setBusyTab(null);
    }
  }

  async function handleToggleFlashcard(cardId: string, mastered: boolean) {
    if (!workspace || !backendOnline) return;
    setFlashcards((prev) =>
      prev.map((c) => (c.card_id === cardId ? { ...c, mastered } : c))
    );
    try {
      const updated = await updateLiveFlashcard(workspace.workspace_id, cardId, mastered);
      setFlashcards((prev) =>
        prev.map((c) => (c.card_id === cardId ? updated : c))
      );
    } catch {
      setFlashcards((prev) =>
        prev.map((c) => (c.card_id === cardId ? { ...c, mastered: !mastered } : c))
      );
    }
  }

  async function handleRateFlashcard(cardId: string, rating: SpacedRating) {
    if (!workspace || !backendOnline) return;
    try {
      const updated = await rateLiveFlashcard(workspace.workspace_id, cardId, rating);
      setFlashcards((prev) =>
        prev.map((c) => (c.card_id === cardId ? updated : c))
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not schedule flashcard review.");
    }
  }

  async function handleDeleteFlashcard(cardId: string) {
    if (!workspace || !backendOnline) return;
    setFlashcards((prev) => prev.filter((c) => c.card_id !== cardId));
    await deleteLiveFlashcard(workspace.workspace_id, cardId);
  }

  async function handleSaveNote(
    title: string,
    content: string,
    docId?: string,
    quote?: string
  ) {
    if (!workspace || !backendOnline) return;
    try {
      const saved = await createLiveNote(workspace.workspace_id, {
        title,
        content,
        doc_id: docId ?? null,
        quote: quote ?? null,
      });
      setNotes((prev) => [saved, ...prev]);
    } catch {
      setErrorMsg("Could not save note.");
    }
  }

  async function handleDeleteNote(noteId: string) {
    setNotes((prev) => prev.filter((n) => n.note_id !== noteId));
    if (workspace && backendOnline) {
      await deleteLiveNote(workspace.workspace_id, noteId);
    }
  }

  const tabIndex = useMemo(
    () => STUDY_TABS.findIndex((t) => t.id === activeTab),
    [activeTab]
  );

  const curtainOverlay =
    authCurtain.phase !== "idle" ? (
      <div
        aria-live="polite"
        className={`fixed inset-0 z-50 bg-canvas flex flex-col items-center justify-center transition-all duration-[650ms] ease-spring ${
          authCurtain.phase === "fading"
            ? "opacity-0 scale-[1.015] pointer-events-none"
            : "opacity-100 scale-100"
        }`}
      >
        <div className="flex flex-col items-center text-center gap-3.5 animate-curtain-in">
          <VerityWordmark size="lg" />
          <div className="flex items-center gap-2 text-ink-secondary">
            <span className="w-1.5 h-1.5 rounded-full bg-sage animate-soft-pulse" />
            <p className="font-body text-body-sm">{authCurtain.label}</p>
          </div>
        </div>
      </div>
    ) : null;

  // Auth Gate with smooth handwritten intro & sign-out handoff overlay
  if (!authChecked) {
    return <VeritySplash exiting={false} />;
  }

  if (backendOnline && !currentUser) {
    const authRevealed = splashExiting && authCurtain.phase !== "entering" && !viewSwitching;
    return (
      <>
        {!splashHidden && <VeritySplash exiting={splashExiting} />}
        {curtainOverlay}
        <div
          className={`transition-all duration-500 ease-spring ${
            authRevealed
              ? "opacity-100 translate-y-0 scale-100"
              : "opacity-0 translate-y-2 scale-[0.994]"
          }`}
        >
          {signedOutView === "landing" ? (
            <LandingPage
              onStartStudying={() => transitionSignedOutView("auth", "register")}
              onSignIn={() => transitionSignedOutView("auth", "login")}
            />
          ) : (
            <AuthScreen
              initialMode={authInitialMode}
              onAuthenticated={handleAuthenticated}
              onBackToLanding={() => transitionSignedOutView("landing")}
            />
          )}
        </div>
      </>
    );
  }

  const activeRuns = activeTab === "ask" ? qaRuns : [];

  const activeTabMeta = useMemo(
    () => STUDY_TABS.find((t) => t.id === activeTab) ?? STUDY_TABS[0],
    [activeTab]
  );

  const hasActiveProof = Boolean(activeSpan || selectedClaim);

  const workspaceRevealed = authCurtain.phase !== "entering";

  return (
    <div className="h-[100dvh] flex flex-col overflow-hidden bg-canvas text-ink">
      {!splashHidden && <VeritySplash exiting={splashExiting} />}
      {curtainOverlay}

      {/* EDITORIAL TOP NAVIGATION BAR (Slim single-row on mobile, 3-part on desktop) */}
      <header
        className={`sticky top-0 z-30 h-13 sm:h-14 shrink-0 bg-canvas/95 backdrop-blur-sm border-b border-border px-3.5 sm:px-gutter-xl flex items-center justify-between gap-2 lg:gap-gutter-md transition-all duration-700 ease-spring ${
          workspaceRevealed ? "opacity-100 translate-y-0" : "opacity-0 -translate-y-1.5"
        }`}
      >
        {/* Left: Editorial verity wordmark + desktop class name / mobile Sources pill */}
        <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
          <VerityWordmark size="md" />
          <span className="hidden lg:inline h-4 w-px bg-border shrink-0" aria-hidden="true" />
          <span className="hidden lg:inline font-body text-body-sm text-ink-secondary truncate max-w-[160px] xl:max-w-none">
            {workspace?.name ?? "Study Workspace"}
          </span>

          {/* Mobile: compact Sources drawer toggle */}
          {activeTab !== "writing" && (
            <button
              type="button"
              onClick={() =>
                setMobilePane((p) => (p === "sources" ? "study" : "sources"))
              }
              className={`lg:hidden inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-label text-[12px] transition-colors ${
                mobilePane === "sources"
                  ? "bg-cta text-on-cta border-cta"
                  : "bg-surface border-border text-ink"
              }`}
            >
              <svg className="w-3.5 h-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                <path d="M4 6h16M4 12h16M4 18h10" strokeLinecap="round" />
              </svg>
              <span>Sources</span>
              <span
                className={`font-mono text-[10.5px] px-1.5 rounded-full ${
                  mobilePane === "sources"
                    ? "bg-on-cta/20 text-on-cta"
                    : "bg-card text-ink-secondary"
                }`}
              >
                {documents.length}
              </span>
            </button>
          )}
        </div>

        {/* Center (Desktop lg+): Clean Editorial 5-Tab Segmented Control */}
        <div className="hidden lg:block">
          <div
            role="tablist"
            aria-label="Study tools"
            className="relative grid grid-cols-5 p-1 rounded-full bg-surface border border-border shrink-0"
          >
            <span
              aria-hidden="true"
              style={{ transform: `translateX(${tabIndex * 100}%)` }}
              className="pointer-events-none absolute top-1 bottom-1 left-1 w-[calc(20%-1.6px)] rounded-full bg-card border border-border shadow-editorial transition-transform duration-300 ease-spring"
            />
            {STUDY_TABS.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  role="tab"
                  aria-selected={active}
                  type="button"
                  onClick={() => {
                    setActiveTab(tab.id);
                    setMobilePane("study");
                  }}
                  className={`relative z-10 inline-flex items-center justify-center gap-1.5 px-3 py-1 rounded-full font-label text-label-md whitespace-nowrap transition-colors duration-state-change ${
                    active
                      ? "text-ink"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  <TabIcon id={tab.id} active={active} />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right: Mobile Reader toggle + User Profile / Sign Out */}
        <div className="flex items-center gap-2 shrink-0">
          {activeTab !== "writing" && documents.length > 0 && (
            <button
              type="button"
              onClick={() =>
                setMobilePane((p) => (p === "reader" ? "study" : "reader"))
              }
              className={`lg:hidden inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-label text-[12px] transition-colors ${
                mobilePane === "reader"
                  ? "bg-cta text-on-cta border-cta"
                  : hasActiveProof
                  ? "bg-sage-soft border-sage/30 text-sage"
                  : "bg-surface border-border text-ink-secondary"
              }`}
            >
              {hasActiveProof && mobilePane !== "reader" && (
                <span className="w-1.5 h-1.5 rounded-full bg-sage shrink-0" />
              )}
              <span>Reader</span>
            </button>
          )}

          {currentUser && (
            <div className="flex items-center gap-1.5 sm:gap-2">
              <button
                type="button"
                onClick={() => setSignOutModalOpen(true)}
                className="lg:pointer-events-none w-7 h-7 rounded-full bg-sage-soft border border-sage/20 text-sage font-label text-label-md flex items-center justify-center uppercase shrink-0"
                title={`${currentUser.name} (${currentUser.email}) — tap to sign out`}
                aria-label="Account and sign out"
              >
                {currentUser.name.charAt(0)}
              </button>
              <span className="hidden xl:inline font-label text-label-md text-ink max-w-[96px] truncate">
                {currentUser.name.split(" ")[0]}
              </span>
              <button
                type="button"
                onClick={() => setSignOutModalOpen(true)}
                className="hidden sm:inline-flex px-2.5 py-1 rounded-full text-ink-secondary hover:text-status-error hover:bg-status-error-bg font-label text-label-md transition-colors duration-state-change"
              >
                Sign Out
              </button>
            </div>
          )}
        </div>
      </header>

      {/* 3-COLUMN EDITORIAL WORKSPACE */}
      <main
        className={`flex-1 flex flex-col lg:flex-row min-h-0 p-2 sm:p-gutter-lg gap-2 sm:gap-gutter-lg overflow-hidden transition-all duration-700 ease-spring ${
          workspaceRevealed
            ? "opacity-100 translate-y-0 scale-100"
            : "opacity-0 translate-y-3 scale-[0.992]"
        }`}
        style={{ transitionDelay: workspaceRevealed ? "70ms" : "0ms" }}
      >
        {/* 1. LEFT SIDEBAR (Soft Linen Surface) */}
        <aside
          className={`${
            activeTab !== "writing" && mobilePane !== "sources"
              ? "hidden lg:flex"
              : "flex"
          } ${
            activeTab === "writing" ? "hidden lg:flex" : ""
          } flex-1 lg:flex-none w-full lg:w-[252px] shrink-0 bg-surface rounded-lg border border-border p-4 flex-col justify-between gap-gutter-lg overflow-y-auto`}
        >
          <div className="flex flex-col gap-5 sm:gap-6">
            {/* Mobile Sources Header with 1-tap Done button */}
            <div className="lg:hidden flex items-center justify-between gap-2 pb-2.5 border-b border-border">
              <div className="min-w-0">
                <p className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                  Class &amp; Readings
                </p>
                <p className="font-title text-[15px] text-ink truncate">
                  {workspace?.name ?? "Study Workspace"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setMobilePane("study")}
                className="px-3.5 py-1.5 rounded-full bg-cta text-on-cta font-label text-[12px] shrink-0"
              >
                Done
              </button>
            </div>
            {/* MY CLASSES */}
            {backendOnline && (
              <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between px-1">
                  <h2 className="font-label text-[11px] font-medium text-ink-muted uppercase tracking-[0.08em]">
                    Classes · {workspaces.length}
                  </h2>
                  <button
                    type="button"
                    onClick={() => setCreatingNotebook((v) => !v)}
                    className="font-label text-label-md text-sage hover:underline"
                  >
                    {creatingNotebook ? "Cancel" : "+ New"}
                  </button>
                </div>

                {creatingNotebook && (
                  <form
                    onSubmit={handleCreateNotebook}
                    className="bg-card rounded-md border border-border p-2 flex gap-1.5 animate-pop-in"
                  >
                    <input
                      type="text"
                      autoFocus
                      value={newNotebookName}
                      onChange={(e) => setNewNotebookName(e.target.value)}
                      placeholder="e.g. BIO 201..."
                      className="flex-1 min-w-0 bg-surface rounded-sm px-2.5 py-1.5 font-body text-body-sm text-ink placeholder:text-ink-muted focus:outline-none focus:ring-1 focus:ring-sage"
                    />
                    <button
                      type="submit"
                      className="px-3 py-1 rounded-sm bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md shrink-0 transition-colors"
                    >
                      Add
                    </button>
                  </form>
                )}

                <div className="bg-card rounded-md border border-border divide-y divide-border overflow-hidden">
                  {workspaces.map((ws) => {
                    const active = workspace?.workspace_id === ws.workspace_id;
                    return (
                      <div
                        key={ws.workspace_id}
                        className={`flex items-center justify-between gap-2 px-3 py-2 transition-colors duration-state-change ${
                          active ? "bg-sage-soft" : "hover:bg-surface/70"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => openLiveWorkspace(ws)}
                          className="flex-1 min-w-0 text-left flex items-center gap-2"
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                              active ? "bg-sage" : "bg-border-strong"
                            }`}
                            aria-hidden="true"
                          />
                          <span
                            className={`truncate font-label text-[13px] ${
                              active ? "text-ink font-medium" : "text-ink-secondary"
                            }`}
                          >
                            {ws.name}
                          </span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteNotebook(ws.workspace_id)}
                          aria-label={`Delete ${ws.name}`}
                          className="text-[11px] text-ink-muted hover:text-status-error px-1 transition-colors"
                        >
                          ✕
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* NOTES & PDFs */}
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between px-1">
                <h2 className="font-label text-[11px] font-medium text-ink-muted uppercase tracking-[0.08em]">
                  Sources · {documents.length}
                </h2>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept={ACCEPTED_FILE_TYPES}
                  onChange={handleFileUpload}
                  className="hidden"
                />
                {backendOnline && (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setUrlModalOpen((v) => !v);
                        setPasteModalOpen(false);
                      }}
                      className="font-label text-label-md text-sage hover:underline"
                    >
                      + Link
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setPasteModalOpen((v) => !v);
                        setUrlModalOpen(false);
                      }}
                      className="font-label text-label-md text-sage hover:underline"
                    >
                      + Paste
                    </button>
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      className="font-label text-label-md text-sage hover:underline"
                    >
                      + File
                    </button>
                  </div>
                )}
              </div>

              {ingestingStatus && (
                <div className="rounded-md bg-sage-soft border border-sage/25 px-3 py-2 flex items-center gap-2 font-body text-[12px] text-sage animate-pop-in">
                  <span className="w-2 h-2 rounded-full bg-sage animate-pulse shrink-0" />
                  <span className="truncate">{ingestingStatus}</span>
                </div>
              )}

              {urlModalOpen && (
                <form
                  onSubmit={handleUrlSubmit}
                  className="bg-card rounded-md border border-border p-3 space-y-2 animate-pop-in"
                >
                  <input
                    type="url"
                    required
                    value={urlInput}
                    onChange={(e) => setUrlInput(e.target.value)}
                    placeholder="YouTube video or article URL..."
                    className="w-full bg-surface border border-border rounded-sm px-2.5 py-1.5 font-body text-body-sm text-ink placeholder:text-ink-muted focus:border-sage focus:outline-none"
                  />
                  <input
                    type="text"
                    value={urlTitle}
                    onChange={(e) => setUrlTitle(e.target.value)}
                    placeholder="Optional custom title"
                    className="w-full bg-surface border border-border rounded-sm px-2.5 py-1.5 font-body text-body-sm text-ink placeholder:text-ink-muted focus:border-sage focus:outline-none"
                  />
                  <div className="flex justify-end gap-1.5">
                    <button
                      type="button"
                      onClick={() => setUrlModalOpen(false)}
                      className="px-2.5 py-1 rounded-full font-label text-label-md text-ink-secondary hover:text-ink"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={ingestingStatus !== null}
                      className="px-3.5 py-1 rounded-full bg-cta text-on-cta hover:bg-cta-hover disabled:opacity-40 font-label text-label-md transition-colors"
                    >
                      Import
                    </button>
                  </div>
                </form>
              )}

              {pasteModalOpen && (
                <form
                  onSubmit={handlePasteSourceSubmit}
                  className="bg-card rounded-md border border-border p-3 space-y-2 animate-pop-in"
                >
                  <input
                    type="text"
                    value={pasteTitle}
                    onChange={(e) => setPasteTitle(e.target.value)}
                    placeholder="Title (e.g. Week 4 Lecture)"
                    className="w-full bg-surface border border-border rounded-sm px-2.5 py-1.5 font-body text-body-sm text-ink placeholder:text-ink-muted focus:border-sage focus:outline-none"
                  />
                  <textarea
                    rows={4}
                    value={pasteContent}
                    onChange={(e) => setPasteContent(e.target.value)}
                    placeholder="Paste lecture notes, textbook excerpt, or study guide..."
                    className="w-full bg-surface border border-border rounded-sm p-2.5 font-body text-body-sm text-ink placeholder:text-ink-muted focus:border-sage focus:outline-none resize-none"
                  />
                  <div className="flex justify-end gap-1.5">
                    <button
                      type="button"
                      onClick={() => setPasteModalOpen(false)}
                      className="px-2.5 py-1 rounded-full font-label text-label-md text-ink-secondary hover:text-ink"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="px-3.5 py-1 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md transition-colors"
                    >
                      Add
                    </button>
                  </div>
                </form>
              )}

              <div className="bg-card rounded-md border border-border divide-y divide-border overflow-hidden">
                {documents.length === 0 ? (
                  <div className="p-3.5 font-body text-[12px] text-ink-secondary leading-relaxed">
                    Add <strong className="text-ink font-medium">PDF, PPTX, DOCX</strong>, audio/video recordings, whiteboard photos, or a{" "}
                    <strong className="text-ink font-medium">YouTube</strong> link.
                  </div>
                ) : (
                  documents.map((doc) => {
                    const isFocused = forcedDocId === doc.doc_id;
                    const badge = SOURCE_TYPE_BADGE[doc.source_type] ?? doc.source_type.toUpperCase();
                    const isMedia =
                      doc.source_type === "video" ||
                      doc.source_type === "audio" ||
                      doc.source_type === "youtube";
                    return (
                      <div
                        key={doc.doc_id}
                        className={`px-3 py-2.5 transition-colors duration-state-change flex items-start gap-2.5 ${
                          isFocused ? "bg-sage-soft" : "hover:bg-surface/70"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => {
                            setActiveSpan(null);
                            setForcedDocId(doc.doc_id);
                            setMobilePane("reader");
                          }}
                          className="flex-1 min-w-0 text-left flex items-start gap-2.5"
                        >
                          <span
                            className={`px-1.5 h-6 min-w-[34px] rounded-sm border font-mono text-[9.5px] font-semibold tracking-tight flex items-center justify-center shrink-0 mt-0.5 ${
                              isMedia
                                ? "bg-terracotta-soft border-terracotta/25 text-terracotta"
                                : "bg-surface border-border text-sage"
                            }`}
                            aria-hidden="true"
                          >
                            {badge}
                          </span>
                          <span className="min-w-0 flex-1 flex flex-col">
                            <span className="font-label text-[12.5px] text-ink leading-snug break-words">
                              {doc.title}
                            </span>
                            <span className="font-mono text-[11px] text-ink-muted tabular-nums">
                              {formatDocMeta(doc.canonical_text.length, doc.source_type)}
                            </span>
                          </span>
                        </button>
                        {backendOnline && (
                          <button
                            type="button"
                            onClick={() => handleDeleteDocument(doc.doc_id)}
                            aria-label={`Remove ${doc.title}`}
                            className="text-[11px] text-ink-muted hover:text-status-error pt-1 transition-colors"
                          >
                            ✕
                          </button>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </div>

            {/* SAVED NOTES */}
            <div className="flex flex-col gap-2">
              <h2 className="px-1 font-label text-[11px] font-medium text-ink-muted uppercase tracking-[0.08em]">
                Saved Notes · {notes.length}
              </h2>
              <div className="bg-card rounded-md border border-border p-3.5">
                {notes.length === 0 ? (
                  <p className="font-body text-[12px] text-ink-muted leading-relaxed">
                    Pin passages or exam takeaways from your Source Reader here.
                  </p>
                ) : (
                  <div className="divide-y divide-border -my-1.5">
                    {notes.map((n) => (
                      <div key={n.note_id} className="py-2 space-y-1 animate-fade-up">
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-label text-[11px] text-terracotta truncate">
                            {n.title}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleDeleteNote(n.note_id)}
                            className="text-[11px] text-ink-muted hover:text-status-error"
                            aria-label="Remove note"
                          >
                            ✕
                          </button>
                        </div>
                        <p className="font-body text-[12px] text-ink-secondary line-clamp-2">
                          {n.content}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </aside>

        {/* 2 & 3. CENTER + RIGHT PANES */}
        {activeTab === "writing" ? (
          <WritingStudioView backendOnline={backendOnline} />
        ) : (
          <>
            {/* 2. CENTER PANE (45% — Pure White Editorial Card) */}
            <section
              aria-label="Active Study Tool"
              className={`${
                mobilePane !== "study" ? "hidden lg:flex" : "flex"
              } flex-1 lg:flex-none w-full lg:w-[45%] shrink-0 bg-card rounded-lg border border-border shadow-editorial flex-col min-w-0 overflow-hidden`}
            >
              <div className="flex-1 overflow-y-auto p-4 sm:p-6 flex flex-col gap-4 sm:gap-gutter-lg">
                {errorMsg && (
                  <div className="rounded-md bg-status-error-bg border border-status-error/25 px-3.5 py-2.5 font-body text-body-sm text-status-error animate-pop-in">
                    {errorMsg}
                  </div>
                )}

                {loading ? (
                  <div className="py-8 space-y-4">
                    <div className="h-4 w-3/4 rounded-full verity-shimmer" />
                    <div className="h-4 w-full rounded-full verity-shimmer" />
                    <div className="h-4 w-5/6 rounded-full verity-shimmer" />
                  </div>
                ) : documents.length === 0 ? (
                  <div className="my-auto flex flex-col items-center text-center px-6 py-12 space-y-5 animate-fade-up">
                    <span className="px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] tracking-[0.06em] uppercase">
                      Editorial Study Workspace
                    </span>
                    <div className="space-y-2 max-w-sm">
                      <h2 className="font-editorial text-[32px] leading-[1.12] text-ink">
                        Study from your <em className="italic">actual</em> readings.
                      </h2>
                      <p className="font-body text-body-sm text-ink-secondary text-pretty leading-relaxed">
                        Upload PowerPoint slides, PDFs, Word docs, lecture audio/video, whiteboard photos, or YouTube links — VERITY transcribes everything and grounds every answer, quiz, and flashcard in your exact sources.
                      </p>
                    </div>
                    {backendOnline ? (
                      <div className="flex flex-wrap items-center justify-center gap-2.5 pt-1">
                        <button
                          type="button"
                          onClick={() => fileInputRef.current?.click()}
                          className="px-5 py-2 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md active:scale-[0.98] transition-all"
                        >
                          Upload File / Media
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setUrlModalOpen(true);
                            setPasteModalOpen(false);
                          }}
                          className="px-5 py-2 rounded-full bg-surface border border-border text-ink hover:border-border-strong font-label text-label-md active:scale-[0.98] transition-all"
                        >
                          YouTube / Link
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setPasteModalOpen(true);
                            setUrlModalOpen(false);
                          }}
                          className="px-5 py-2 rounded-full bg-surface border border-border text-ink hover:border-border-strong font-label text-label-md active:scale-[0.98] transition-all"
                        >
                          Paste Notes
                        </button>
                        <button
                          type="button"
                          onClick={handleLoadSampleClass}
                          className="w-full pt-2 font-label text-label-md text-sage hover:underline"
                        >
                          Or try a sample class (BIO 201 · Sleep &amp; Memory) →
                        </button>
                      </div>
                    ) : (
                      <div className="rounded-md bg-status-warning-bg border border-status-warning/25 px-4 py-3 space-y-2 max-w-sm">
                        <p className="font-label text-label-md text-status-warning">
                          Backend server is offline or still waking up
                        </p>
                        <p className="font-body text-[12px] text-ink-secondary">
                          Trying API:{" "}
                          <code className="font-mono text-ink break-all">
                            {DISPLAY_API_TARGET}
                          </code>
                        </p>
                        <button
                          type="button"
                          onClick={() => window.location.reload()}
                          className="px-4 py-1.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-md transition-colors"
                        >
                          Retry Connection
                        </button>
                      </div>
                    )}
                  </div>
                ) : activeTab === "quiz" ? (
                  <div className="flex flex-col h-full gap-4">
                    {/* Sub-mode switcher: Multiple Choice Exam vs Feynman Explain-It-Back */}
                    <div className="flex items-center justify-between gap-2 pb-1 border-b border-border/70">
                      <div className="inline-flex rounded-full bg-surface border border-border p-0.5 text-[12px]">
                        <button
                          type="button"
                          onClick={() => setQuizSubMode("mcq")}
                          className={`px-3 py-1 rounded-full font-label transition-colors ${
                            quizSubMode === "mcq"
                              ? "bg-card text-ink border border-border shadow-editorial"
                              : "text-ink-secondary hover:text-ink"
                          }`}
                        >
                          Multiple Choice
                        </button>
                        <button
                          type="button"
                          onClick={() => setQuizSubMode("feynman")}
                          className={`px-3 py-1 rounded-full font-label transition-colors ${
                            quizSubMode === "feynman"
                              ? "bg-card text-ink border border-border shadow-editorial"
                              : "text-ink-secondary hover:text-ink"
                          }`}
                        >
                          Explain Back (Feynman)
                        </button>
                      </div>
                      <span className="hidden sm:inline font-label text-[11px] text-ink-muted uppercase tracking-[0.06em]">
                        {quizSubMode === "mcq" ? "Exam Drill" : "Memory Grader"}
                      </span>
                    </div>

                    {quizSubMode === "mcq" ? (
                      <PracticeQuizPane
                        quiz={activeQuiz}
                        generating={busyTab === "quiz"}
                        hasSources={documents.length > 0}
                        onGenerate={handleGenerateQuiz}
                        onJumpToSource={(span, openReader = true) => {
                          setSelectedClaim(null);
                          setForcedDocId(null);
                          setActiveSpan(span);
                          if (openReader) setMobilePane("reader");
                        }}
                      />
                    ) : (
                      <FeynmanPane
                        result={feynmanResult}
                        grading={busyTab === "quiz"}
                        hasSources={documents.length > 0}
                        onGrade={handleGradeFeynman}
                        onReset={() => setFeynmanResult(null)}
                        onJumpToSource={(span) => {
                          setSelectedClaim(null);
                          setForcedDocId(null);
                          setActiveSpan(span);
                          setMobilePane("reader");
                        }}
                      />
                    )}
                  </div>
                ) : activeTab === "flashcards" ? (
                  <FlashcardsPane
                    workspaceName={workspace?.name ?? "Study Deck"}
                    cards={flashcards}
                    generating={busyTab === "flashcards"}
                    hasSources={documents.length > 0}
                    onGenerate={handleGenerateFlashcards}
                    onToggleMastered={handleToggleFlashcard}
                    onRateCard={handleRateFlashcard}
                    onDeleteCard={handleDeleteFlashcard}
                    onExplainConcept={jumpToExplainConcept}
                    onJumpToSource={(span) => {
                      setSelectedClaim(null);
                      setForcedDocId(null);
                      setActiveSpan(span);
                      setMobilePane("reader");
                    }}
                  />
                ) : activeTab === "reviewer" ? (
                  <StudySheetPane
                    workspaceName={workspace?.name ?? "Study Sheet"}
                    documents={documents}
                    backendOnline={backendOnline}
                    subMode={studySheetSubMode}
                    onChangeSubMode={setStudySheetSubMode}
                    studyGuide={studyGuide}
                    guideLoading={guideLoading}
                    onGenerateGuide={handleGenerateStudyGuide}
                    conceptResult={conceptResult}
                    conceptLoading={conceptLoading}
                    initialConceptQuery={conceptQuerySeed}
                    onExplainConcept={handleExplainConcept}
                    reviewerRun={reviewerRun}
                    reviewerLoading={busyTab === "reviewer"}
                    reviewerTopic={reviewerTopic}
                    onChangeReviewerTopic={setReviewerTopic}
                    onGenerateReviewer={() => void handleGenerateReviewer()}
                    selectedClaim={selectedClaim}
                    activeSpan={activeSpan}
                    onSelectClaim={(cv) => {
                      setActiveSpan(null);
                      setForcedDocId(null);
                      setSelectedClaim(cv);
                      if (typeof window !== "undefined" && window.innerWidth < 1024) {
                        setMobilePane("reader");
                      }
                    }}
                    onJumpToSource={(span) => {
                      setSelectedClaim(null);
                      setForcedDocId(null);
                      setActiveSpan(span);
                      setMobilePane("reader");
                    }}
                  />
                ) : (
                  /* ASK NOTES (Multi-Turn Thread) */
                  <>
                    {activeRuns.length === 0 && busyTab !== "ask" ? (
                      <div className="my-auto flex flex-col items-center text-center px-6 py-10 space-y-5 animate-fade-up">
                        <span className="px-3 py-1 rounded-full bg-sage-soft text-sage font-label text-[11px] uppercase tracking-[0.06em]">
                          Ask Notes
                        </span>
                        <div className="space-y-1.5 max-w-sm">
                          <h2 className="font-editorial text-[30px] leading-tight text-ink">
                            Ask <em className="italic">anything</em> in your readings.
                          </h2>
                          <p className="font-body text-body-sm text-ink-secondary">
                            Every sentence links back to the exact line in your uploaded PDFs and flags when two readings disagree.
                          </p>
                        </div>

                        {backendOnline && (
                          <div className="flex flex-wrap items-center justify-center gap-2 max-w-md pt-1">
                            {EXAM_QUICK_PROMPTS.map((chip) => (
                              <button
                                key={chip.label}
                                type="button"
                                onClick={() => askQuestionText(chip.prompt)}
                                className="px-3.5 py-1.5 rounded-full bg-surface border border-border hover:border-sage hover:bg-sage-soft/60 font-label text-[12px] text-ink transition-colors active:scale-[0.98]"
                              >
                                {chip.label}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="flex flex-col gap-6">
                        {activeRuns.map((run) => (
                          <div key={run.run_id} className="flex flex-col gap-4">
                            {/* Editorial Question Callout */}
                            <div className="flex justify-end animate-fade-up">
                              <div className="max-w-[86%] bg-surface border border-border rounded-lg px-4 py-2.5">
                                <p className="font-body text-body-md text-ink text-pretty">
                                  {run.input_text}
                                </p>
                              </div>
                            </div>

                            <article className="flex flex-col gap-3.5">
                              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2.5">
                                <span className="font-title text-title-sm text-ink">
                                  Grounded Answer
                                </span>
                                <div className="flex items-center gap-2">
                                  {backendOnline && (
                                    <button
                                      type="button"
                                      onClick={() => jumpToExplainConcept(run.input_text)}
                                      className="px-2.5 py-1 rounded-full bg-sage-soft border border-sage/25 font-label text-[11.5px] text-sage hover:bg-sage-soft/80 transition-colors"
                                    >
                                      Explain like I&apos;m 5 →
                                    </button>
                                  )}
                                  <span className="font-label text-[11px] text-ink-muted uppercase tracking-[0.06em]">
                                    {run.claims.length} points
                                  </span>
                                </div>
                              </div>

                              <div className="flex flex-col gap-2 text-ink">
                                {run.claims.map((cv, idx) => {
                                  const isSelected =
                                    selectedClaim?.claim.claim_id === cv.claim.claim_id &&
                                    !activeSpan;
                                  const meta = VERDICT_META[cv.verdict];
                                  return (
                                    <div
                                      key={cv.claim.claim_id}
                                      style={{ animationDelay: `${idx * 35}ms` }}
                                      onClick={() => {
                                        setActiveSpan(null);
                                        setForcedDocId(null);
                                        setSelectedClaim(cv);
                                        if (typeof window !== "undefined" && window.innerWidth < 1024) {
                                          setMobilePane("reader");
                                        }
                                      }}
                                      className={`cursor-pointer font-body text-body-md leading-relaxed text-pretty rounded-md px-3 sm:px-3.5 py-2.5 -mx-1 sm:-mx-2 transition-colors duration-state-change animate-fade-up ${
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
                                          setActiveSpan(null);
                                          setForcedDocId(null);
                                          setSelectedClaim(cv);
                                          if (typeof window !== "undefined" && window.innerWidth < 1024) {
                                            setMobilePane("reader");
                                          }
                                        }}
                                        className="inline-flex align-middle ml-1 transition-transform duration-150 hover:scale-[1.03] active:scale-[0.97]"
                                      >
                                        <VerdictBadge verdict={cv.verdict} active={isSelected} />
                                      </button>
                                    </div>
                                  );
                                })}
                              </div>
                            </article>
                          </div>
                        ))}

                        {busyTab === "ask" && (
                          <div className="py-4 space-y-3 animate-fade-up">
                            <div className="flex items-center gap-2 text-body-sm text-sage">
                              <span className="w-2 h-2 rounded-full bg-sage animate-pulse" />
                              <span>
                                Reading your sources and checking citations...
                              </span>
                            </div>
                            <div className="h-4 w-11/12 rounded-full verity-shimmer" />
                            <div className="h-4 w-4/5 rounded-full verity-shimmer" />
                            <div className="h-4 w-9/12 rounded-full verity-shimmer" />
                          </div>
                        )}

                        {activeRuns.length > 0 && busyTab !== "ask" && (
                          <p className="font-body text-[12px] text-ink-muted pt-3 border-t border-border">
                            Select any sentence to inspect the highlighted passage in your sources.
                          </p>
                        )}
                        <div ref={chatEndRef} />
                      </div>
                    )}
                  </>
                )}
              </div>

              {/* Bottom Editorial Prompt Bar (Ask Notes) */}
              {activeTab === "ask" && documents.length > 0 && (
                <div className="p-3 sm:p-4 border-t border-border bg-card shrink-0">
                  <form
                    onSubmit={handleAskSubmit}
                    className="flex items-center gap-2 bg-surface border border-border rounded-full pl-3.5 sm:pl-4 pr-1.5 py-1.5 focus-within:border-sage focus-within:ring-2 focus-within:ring-sage/15 transition-all"
                  >
                    <input
                      type="text"
                      value={questionText}
                      onChange={(e) => setQuestionText(e.target.value)}
                      disabled={!backendOnline}
                      placeholder="Ask a question about your sources..."
                      className="flex-1 min-w-0 bg-transparent border-0 p-0 font-body text-[16px] sm:text-body-md text-ink placeholder:text-ink-muted focus:ring-0 focus:outline-none disabled:opacity-50"
                    />
                    <button
                      type="submit"
                      disabled={
                        !backendOnline ||
                        busyTab !== null ||
                        !questionText.trim()
                      }
                      aria-label="Submit"
                      className="w-9 h-9 sm:w-8 sm:h-8 rounded-full bg-cta text-on-cta hover:bg-cta-hover flex items-center justify-center shrink-0 active:scale-[0.94] disabled:opacity-40 transition-all duration-state-change"
                    >
                      <svg className="w-4 h-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                        <path
                          d="M8 13V3M8 3L3.5 7.5M8 3L12.5 7.5"
                          stroke="currentColor"
                          strokeWidth="1.8"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                    </button>
                  </form>
                </div>
              )}
            </section>

            {/* 3. RIGHT PANE — EDITORIAL SOURCE READER */}
            <div
              className={`${
                mobilePane !== "reader" ? "hidden lg:flex" : "flex"
              } flex-1 min-w-0 min-h-0 flex-col`}
            >
              <SourceReaderPane
                documents={documents}
                activeSpan={activeSpan}
                activeClaim={selectedClaim}
                forcedDocId={forcedDocId}
                onSelectDoc={(docId) => {
                  setActiveSpan(null);
                  setForcedDocId(docId);
                }}
                onSaveQuoteNote={backendOnline ? handleSaveNote : undefined}
                mobileBackLabel={activeTabMeta.label}
                onMobileBack={() => setMobilePane("study")}
              />
            </div>
          </>
        )}
      </main>

      {/* NATIVE MOBILE BOTTOM TAB BAR (5 thumb-friendly tabs, zero horizontal scroll) */}
      <nav
        aria-label="Mobile study navigation"
        className="lg:hidden shrink-0 bg-canvas/95 backdrop-blur-md border-t border-border px-2 pt-1.5 pb-safe"
      >
        <div className="grid grid-cols-5 gap-1 max-w-lg mx-auto">
          {STUDY_TABS.map((tab) => {
            const active = activeTab === tab.id && mobilePane === "study";
            const isTabSelected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => {
                  setActiveTab(tab.id);
                  setMobilePane("study");
                }}
                className={`flex flex-col items-center justify-center gap-0.5 py-1.5 rounded-xl transition-colors active:scale-[0.96] ${
                  isTabSelected ? "text-ink" : "text-ink-muted"
                }`}
              >
                <span
                  className={`px-3 py-1 rounded-full transition-colors ${
                    isTabSelected ? "bg-sage-soft" : "bg-transparent"
                  }`}
                >
                  <TabIcon id={tab.id} active={isTabSelected} />
                </span>
                <span
                  className={`font-label text-[10.5px] leading-tight ${
                    isTabSelected ? "text-ink font-semibold" : "text-ink-muted"
                  }`}
                >
                  {tab.shortLabel}
                </span>
              </button>
            );
          })}
        </div>
      </nav>

      {/* EDITORIAL SIGN-OUT CONFIRMATION MODAL */}
      {signOutModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="signout-dialog-title"
          onClick={() => setSignOutModalOpen(false)}
          onKeyDown={(e) => {
            if (e.key === "Escape") setSignOutModalOpen(false);
          }}
          className="fixed inset-0 z-50 bg-ink/30 backdrop-blur-[2px] flex items-center justify-center p-4 animate-fade-up"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-sm bg-card rounded-lg border border-border shadow-editorial p-6 space-y-5 animate-pop-in"
          >
            <div className="space-y-1.5">
              <p className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
                Confirm Sign Out
              </p>
              <h2
                id="signout-dialog-title"
                className="font-editorial text-[26px] leading-tight text-ink"
              >
                Sign out of <em className="italic">ve</em>rity?
              </h2>
              <p className="font-body text-body-sm text-ink-secondary leading-relaxed">
                {currentUser?.email ? (
                  <>
                    Signed in as <span className="text-ink font-medium">{currentUser.email}</span>.{" "}
                  </>
                ) : null}
                Your notebooks, uploaded readings, quizzes, and flashcards stay safely saved in your account.
              </p>
            </div>

            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                type="button"
                autoFocus
                onClick={() => setSignOutModalOpen(false)}
                className="px-4 py-2 rounded-full bg-surface border border-border hover:border-border-strong font-label text-label-md text-ink transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSignOut}
                className="px-4 py-2 rounded-full bg-status-error text-canvas hover:opacity-90 font-label text-label-md active:scale-[0.98] transition-all"
              >
                Sign Out
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
