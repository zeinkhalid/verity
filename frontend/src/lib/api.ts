import type {
  AuditRunArtifact,
  AuthTokenResponse,
  ConceptExplainResponse,
  DemoPackMeta,
  DocumentRecord,
  EvalReport,
  FeynmanGradeResponse,
  FlashcardCoverage,
  FlashcardRecord,
  NoteRecord,
  QuizSet,
  ReplayBundle,
  SpacedRating,
  StudyGuideResponse,
  UserPublic,
  WorkspaceRecord,
  WritingAnalysisResponse,
  WritingPolishResponse,
} from "./types";

// Route browser requests through same-origin Next.js rewrite (`/backend/*` -> Render/localhost)
// so Brave Shields, Safari ITP, and strict CORS filters never block API calls.
export const API_BASE = "/backend";
export const DISPLAY_API_TARGET =
  process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, "") || "http://localhost:8000";

export const FORCED_REPLAY_MODE = process.env.NEXT_PUBLIC_REPLAY_MODE === "true";

const TOKEN_STORAGE_KEY = "verity_auth_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearStoredToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_STORAGE_KEY);
}

async function authFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });
  if (res.status === 401) {
    clearStoredToken();
  }
  return res;
}

async function extractErrorDetail(res: Response, fallback: string): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
  } catch {
    // ignore JSON parse errors
  }
  return fallback;
}

export const DEMO_PACK_CATALOG: DemoPackMeta[] = [
  {
    pack_id: "sleep_memory_study",
    name: "BIO 201 · Sleep & Memory Readings",
    domain: "Cognitive Neuroscience Study Pack",
    description:
      "Lecture 04, Walker et al. (2023), Chen & Patel Study, and Lab Notes with conflicting nap findings, REM age limits, and caffeine claims.",
  },
  {
    pack_id: "policy_revisions",
    name: "Conflicting Policy Revisions",
    domain: "Enterprise Policy & Compliance",
    description:
      "Conflicting 30-day vs. 14-day refund windows, non-refundable onboarding fees, P0 vs. P2 SLAs, and Q1 EMEA scope.",
  },
  {
    pack_id: "disputed_research",
    name: "Disputed ML Pruning Research",
    domain: "Scientific & ML Literature",
    description:
      "SparseGate synthetic accuracy gains contradicted by out-of-domain drops and strict in-vitro clinical limits.",
  },
  {
    pack_id: "conflicting_rfcs",
    name: "Conflicting Technical RFCs",
    domain: "Architecture & Security Specs",
    description:
      "Superseded 60-minute vs. 15-minute JWT TTLs, deprecated v1 webhooks, and tier-specific API rate limits.",
  },
];

export async function checkBackendHealth(): Promise<{
  online: boolean;
  nliModel?: string;
  llmModel?: string;
  error?: string;
}> {
  if (FORCED_REPLAY_MODE) {
    return { online: false };
  }
  const isRemote = !/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(DISPLAY_API_TARGET);
  const timeoutMs = isRemote ? 65000 : 2500;
  const maxAttempts = isRemote ? 2 : 1;
  let lastError = "Connection timed out";

  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(`${API_BASE}/health`, {
        signal: controller.signal,
        cache: "no-store",
      });
      if (res.ok) {
        const data = await res.json();
        return {
          online: true,
          nliModel: data.nli_model,
          llmModel: data.llm_model,
        };
      }
      lastError = `HTTP ${res.status}`;
    } catch (err) {
      lastError = err instanceof Error ? err.message : "Network error";
    } finally {
      clearTimeout(timer);
    }
    if (attempt + 1 < maxAttempts) {
      await new Promise((r) => setTimeout(r, 2000));
    }
  }
  return { online: false, error: lastError };
}

// === Authentication API ===

export async function registerUser(
  name: string,
  email: string,
  password: string
): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_BASE}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, email, password }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Registration failed."));
  }
  const data: AuthTokenResponse = await res.json();
  setStoredToken(data.access_token);
  return data;
}

export async function loginUser(
  email: string,
  password: string
): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Invalid email or password."));
  }
  const data: AuthTokenResponse = await res.json();
  setStoredToken(data.access_token);
  return data;
}

export async function fetchAuthProviders(): Promise<{
  google_enabled: boolean;
  google_client_id: string | null;
}> {
  try {
    const res = await fetch(`${API_BASE}/api/auth/providers`);
    if (!res.ok) return { google_enabled: false, google_client_id: null };
    return res.json();
  } catch {
    return { google_enabled: false, google_client_id: null };
  }
}

export async function loginWithGoogle(idToken: string): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_BASE}/api/auth/google`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id_token: idToken }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Google Sign-In failed."));
  }
  const data: AuthTokenResponse = await res.json();
  setStoredToken(data.access_token);
  return data;
}

export async function fetchCurrentUser(): Promise<UserPublic | null> {
  if (!getStoredToken()) return null;
  const res = await authFetch("/api/auth/me");
  if (!res.ok) return null;
  return res.json();
}

export function logoutUser(): void {
  clearStoredToken();
}

// === Static Replays & Eval Scorecard ===

export async function loadStaticReplayBundle(packId: string): Promise<ReplayBundle> {
  const res = await fetch(`/replays/${packId}.json`);
  if (!res.ok) {
    throw new Error(`Failed to load static replay bundle for '${packId}'.`);
  }
  return res.json();
}

export async function loadEvalReport(useLiveBackend: boolean): Promise<EvalReport> {
  if (useLiveBackend) {
    try {
      const live = await fetch(`${API_BASE}/api/eval/report`);
      if (live.ok) return live.json();
    } catch {
      // Fall through to bundled report
    }
  }
  const res = await fetch("/eval/latest_report.json");
  if (!res.ok) {
    throw new Error("Evaluation report not found.");
  }
  return res.json();
}

// === Protected Live API Calls ===

export async function loadLiveDemoPack(packId: string): Promise<{
  workspace: WorkspaceRecord;
  documents: DocumentRecord[];
  sample_qa_question: string;
  sample_flawed_ai_draft: string;
}> {
  const res = await authFetch(`/api/demo-packs/${packId}/load`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(
      await extractErrorDetail(res, `Failed to load demo pack '${packId}'.`)
    );
  }
  const loaded = await res.json();
  const fullDocs: DocumentRecord[] = await Promise.all(
    loaded.documents.map(async (summary: { doc_id: string }) => {
      const docRes = await authFetch(`/api/documents/${summary.doc_id}`);
      return docRes.json();
    })
  );
  return {
    workspace: loaded.workspace,
    documents: fullDocs,
    sample_qa_question: loaded.sample_qa_question,
    sample_flawed_ai_draft: loaded.sample_flawed_ai_draft,
  };
}

export async function runLiveAuditDraft(
  workspaceId: string,
  draftText: string
): Promise<AuditRunArtifact> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/audit-draft`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ draft_text: draftText, max_claims: 25 }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Audit draft failed."));
  }
  return res.json();
}

export async function runLiveQA(
  workspaceId: string,
  question: string
): Promise<AuditRunArtifact> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/qa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, max_claims: 20 }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Corpus Q&A failed."));
  }
  return res.json();
}

export async function runLiveStudyReviewer(
  workspaceId: string,
  topic?: string
): Promise<AuditRunArtifact> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/reviewer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic: topic?.trim() || null, max_claims: 12 }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Study reviewer failed."));
  }
  return res.json();
}

export async function listLiveNotes(workspaceId: string): Promise<NoteRecord[]> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/notes`);
  if (!res.ok) return [];
  return res.json();
}

export async function createLiveNote(
  workspaceId: string,
  payload: {
    title: string;
    content: string;
    claim_id?: string | null;
    doc_id?: string | null;
    quote?: string | null;
  }
): Promise<NoteRecord> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/notes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to save note."));
  }
  return res.json();
}

export async function deleteLiveNote(
  workspaceId: string,
  noteId: string
): Promise<void> {
  await authFetch(`/api/workspaces/${workspaceId}/notes/${noteId}`, {
    method: "DELETE",
  });
}

export async function listLiveWorkspaces(): Promise<WorkspaceRecord[]> {
  const res = await authFetch("/api/workspaces");
  if (!res.ok) return [];
  return res.json();
}

export async function createLiveWorkspace(
  name: string,
  description = ""
): Promise<WorkspaceRecord> {
  const res = await authFetch("/api/workspaces", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, description }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to create notebook."));
  }
  return res.json();
}

export async function deleteLiveWorkspace(workspaceId: string): Promise<void> {
  const res = await authFetch(`/api/workspaces/${workspaceId}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to delete notebook."));
  }
}

export async function listLiveDocuments(workspaceId: string): Promise<DocumentRecord[]> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/documents`);
  if (!res.ok) return [];
  const summaries: { doc_id: string }[] = await res.json();
  return Promise.all(
    summaries.map(async (s) => {
      const docRes = await authFetch(`/api/documents/${s.doc_id}`);
      return docRes.json();
    })
  );
}

export async function ingestLiveTextDocument(
  workspaceId: string,
  title: string,
  content: string
): Promise<DocumentRecord> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/documents/text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, source_type: "md", content }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to add text source."));
  }
  const body = await res.json();
  const docRes = await authFetch(`/api/documents/${body.document.doc_id}`);
  return docRes.json();
}

export async function ingestLiveUrlDocument(
  workspaceId: string,
  url: string,
  title?: string
): Promise<DocumentRecord> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/documents/url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url: url.trim(), title: title?.trim() || null }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to import link."));
  }
  const body = await res.json();
  const docRes = await authFetch(`/api/documents/${body.document.doc_id}`);
  return docRes.json();
}

export async function deleteLiveDocument(
  workspaceId: string,
  docId: string
): Promise<void> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/documents/${docId}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to delete document."));
  }
}

export async function listLiveRuns(workspaceId: string): Promise<AuditRunArtifact[]> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/runs`);
  if (!res.ok) return [];
  return res.json();
}

// === Student Study Studio: Practice Quizzes & Flashcards ===

export async function generateLiveQuiz(
  workspaceId: string,
  topic?: string,
  numQuestions = 5
): Promise<QuizSet> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/quiz`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic: topic?.trim() || null,
      num_questions: numQuestions,
    }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to generate practice quiz."));
  }
  return res.json();
}

export async function listLiveQuizzes(workspaceId: string): Promise<QuizSet[]> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/quizzes`);
  if (!res.ok) return [];
  return res.json();
}

export async function generateLiveFlashcards(
  workspaceId: string,
  topic?: string,
  numCards = 12,
  coverage: FlashcardCoverage = "standard"
): Promise<FlashcardRecord[]> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/flashcards/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic: topic?.trim() || null,
      num_cards: numCards,
      coverage,
    }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to generate flashcards."));
  }
  return res.json();
}

export async function listLiveFlashcards(workspaceId: string): Promise<FlashcardRecord[]> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/flashcards?limit=300`);
  if (!res.ok) return [];
  return res.json();
}

export async function generateLiveStudyGuide(
  workspaceId: string,
  topic?: string,
  maxLessons = 6
): Promise<StudyGuideResponse> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/study-guide`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic: topic?.trim() || null,
      max_lessons: maxLessons,
    }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to build guided study lessons."));
  }
  return res.json();
}

export async function explainLiveConcept(
  workspaceId: string,
  concept: string
): Promise<ConceptExplainResponse> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/explain`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ concept: concept.trim() }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to explain concept."));
  }
  return res.json();
}

export async function updateLiveFlashcard(
  workspaceId: string,
  cardId: string,
  mastered: boolean
): Promise<FlashcardRecord> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/flashcards/${cardId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mastered }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to update flashcard."));
  }
  return res.json();
}

export async function rateLiveFlashcard(
  workspaceId: string,
  cardId: string,
  rating: SpacedRating
): Promise<FlashcardRecord> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/flashcards/${cardId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rating }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to schedule flashcard review."));
  }
  return res.json();
}

export async function gradeLiveFeynman(
  workspaceId: string,
  topic: string,
  studentExplanation: string
): Promise<FeynmanGradeResponse> {
  const res = await authFetch(`/api/workspaces/${workspaceId}/feynman`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic: topic.trim(),
      student_explanation: studentExplanation.trim(),
    }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Failed to grade your explanation."));
  }
  return res.json();
}

export async function deleteLiveFlashcard(
  workspaceId: string,
  cardId: string
): Promise<void> {
  await authFetch(`/api/workspaces/${workspaceId}/flashcards/${cardId}`, {
    method: "DELETE",
  });
}

// === Writing Studio (AI-Style Checker & Natural Voice Polisher) ===

export async function analyzeLiveWriting(
  text: string
): Promise<WritingAnalysisResponse> {
  const res = await authFetch("/api/writing/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Style check failed."));
  }
  return res.json();
}

export async function polishLiveWriting(
  text: string,
  tone: "natural" | "academic" | "concise"
): Promise<WritingPolishResponse> {
  const res = await authFetch("/api/writing/polish", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, tone }),
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Polish rewrite failed."));
  }
  return res.json();
}

export async function uploadLiveDocument(
  workspaceId: string,
  file: File
): Promise<DocumentRecord> {
  const form = new FormData();
  form.append("file", file);
  const res = await authFetch(`/api/workspaces/${workspaceId}/documents/upload`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await extractErrorDetail(res, "Upload rejected."));
  }
  const body = await res.json();
  const docRes = await authFetch(`/api/documents/${body.document.doc_id}`);
  return docRes.json();
}
