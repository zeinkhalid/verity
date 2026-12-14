import type {
  AuditRunArtifact,
  DemoPackMeta,
  DocumentRecord,
  EvalReport,
  NoteRecord,
  ReplayBundle,
  WorkspaceRecord,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export const FORCED_REPLAY_MODE = process.env.NEXT_PUBLIC_REPLAY_MODE === "true";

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
}> {
  if (FORCED_REPLAY_MODE) {
    return { online: false };
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 1500);
  try {
    const res = await fetch(`${API_BASE}/health`, { signal: controller.signal });
    if (!res.ok) return { online: false };
    const data = await res.json();
    return {
      online: true,
      nliModel: data.nli_model,
      llmModel: data.llm_model,
    };
  } catch {
    return { online: false };
  } finally {
    clearTimeout(timer);
  }
}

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

export async function loadLiveDemoPack(packId: string): Promise<{
  workspace: WorkspaceRecord;
  documents: DocumentRecord[];
  sample_qa_question: string;
  sample_flawed_ai_draft: string;
}> {
  const res = await fetch(`${API_BASE}/api/demo-packs/${packId}/load`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(`Failed to load demo pack '${packId}' from live backend.`);
  }
  const loaded = await res.json();
  const fullDocs: DocumentRecord[] = await Promise.all(
    loaded.documents.map(async (summary: { doc_id: string }) => {
      const docRes = await fetch(`${API_BASE}/api/documents/${summary.doc_id}`);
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
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/audit-draft`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ draft_text: draftText, max_claims: 25 }),
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`Audit draft failed: ${err}`);
  }
  return res.json();
}

export async function runLiveQA(
  workspaceId: string,
  question: string
): Promise<AuditRunArtifact> {
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/qa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, max_claims: 20 }),
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`Corpus Q&A failed: ${err}`);
  }
  return res.json();
}

export async function runLiveStudyReviewer(
  workspaceId: string,
  topic?: string
): Promise<AuditRunArtifact> {
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/reviewer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic: topic?.trim() || null, max_claims: 12 }),
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`Study reviewer failed: ${err}`);
  }
  return res.json();
}

export async function listLiveNotes(workspaceId: string): Promise<NoteRecord[]> {
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/notes`);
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
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/notes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error("Failed to save note.");
  }
  return res.json();
}

export async function deleteLiveNote(
  workspaceId: string,
  noteId: string
): Promise<void> {
  await fetch(`${API_BASE}/api/workspaces/${workspaceId}/notes/${noteId}`, {
    method: "DELETE",
  });
}

export async function uploadLiveDocument(
  workspaceId: string,
  file: File
): Promise<DocumentRecord> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/documents/upload`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`Upload rejected: ${detail}`);
  }
  const body = await res.json();
  const docRes = await fetch(`${API_BASE}/api/documents/${body.document.doc_id}`);
  return docRes.json();
}
