/**
 * Client-side 1-click export helpers for verity:
 * - Study Sheet -> Markdown (.md)
 * - Study Sheet -> Clean print-ready / Save-as-PDF sheet
 * - Flashcards -> Anki-compatible CSV (.csv)
 */

import type { AuditRunArtifact, FlashcardRecord } from "./types";
import { VERDICT_META } from "@/components/VerdictBadge";

function slugify(name: string): string {
  const cleaned = name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return cleaned || "verity-export";
}

function triggerDownload(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function escapeCsvCell(value: string): string {
  const normalized = value.replace(/\r?\n/g, " ").trim();
  if (/[",]/.test(normalized)) {
    return `"${normalized.replace(/"/g, '""')}"`;
  }
  return normalized;
}

export function exportStudySheetMarkdown(
  workspaceName: string,
  run: AuditRunArtifact
): void {
  const date = new Date().toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
  const lines: string[] = [
    `# ${workspaceName} — Study Sheet`,
    `_Generated with verity · ${date}_`,
    "",
  ];

  for (const cv of run.claims) {
    const label = VERDICT_META[cv.verdict]?.pillLabel ?? cv.verdict;
    const primarySpan = cv.supporting_spans[0] ?? cv.contradicting_spans[0];
    const sourceSuffix = primarySpan ? ` — _Source: ${primarySpan.doc_title}_` : "";
    lines.push(`- ${cv.claim.text} **[${label}]**${sourceSuffix}`);
    if (cv.verdict === "DISPUTED" && cv.supporting_spans[0] && cv.contradicting_spans[0]) {
      lines.push(
        `  - Supports (${cv.supporting_spans[0].doc_title}): "${cv.supporting_spans[0].verbatim_quote}"`
      );
      lines.push(
        `  - Disagrees (${cv.contradicting_spans[0].doc_title}): "${cv.contradicting_spans[0].verbatim_quote}"`
      );
    }
  }

  triggerDownload(
    `${slugify(workspaceName)}-study-sheet.md`,
    lines.join("\n") + "\n",
    "text/markdown;charset=utf-8"
  );
}

export function printStudySheetPdf(
  workspaceName: string,
  run: AuditRunArtifact
): void {
  const win = window.open("", "_blank", "width=840,height=960");
  if (!win) return;

  const date = new Date().toLocaleDateString(undefined, {
    year: "numeric",
    month: "long",
    day: "numeric",
  });

  const itemsHtml = run.claims
    .map((cv) => {
      const meta = VERDICT_META[cv.verdict];
      const span = cv.supporting_spans[0] ?? cv.contradicting_spans[0];
      const sourceNote = span
        ? `<div class="source">Source: ${escapeHtml(span.doc_title)} — &ldquo;${escapeHtml(
            span.verbatim_quote.slice(0, 220)
          )}&rdquo;</div>`
        : "";
      return `
        <li class="item">
          <div class="claim">
            <span>${escapeHtml(cv.claim.text)}</span>
            <span class="badge">${escapeHtml(meta?.pillLabel ?? cv.verdict)}</span>
          </div>
          ${sourceNote}
        </li>
      `;
    })
    .join("");

  win.document.write(`<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(workspaceName)} — verity Study Sheet</title>
  <style>
    body {
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: #1E221A;
      background: #FAF9F6;
      margin: 40px auto;
      max-width: 720px;
      padding: 0 24px;
      line-height: 1.65;
    }
    header {
      border-bottom: 1px solid #E4E1D8;
      padding-bottom: 14px;
      margin-bottom: 24px;
    }
    .brand {
      font-size: 13px;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: #4A5D4E;
      margin-bottom: 6px;
    }
    h1 {
      margin: 0;
      font-size: 24px;
      font-weight: 600;
      letter-spacing: -0.02em;
    }
    .meta {
      margin-top: 4px;
      font-size: 13px;
      color: #5C6056;
    }
    ul {
      list-style: none;
      padding: 0;
      margin: 0;
    }
    .item {
      padding: 12px 0;
      border-bottom: 1px solid #E4E1D8;
      break-inside: avoid;
    }
    .claim {
      font-size: 14.5px;
    }
    .badge {
      display: inline-block;
      margin-left: 8px;
      padding: 1px 8px;
      font-size: 11px;
      border-radius: 999px;
      background: #E8EDE9;
      color: #4A5D4E;
      font-weight: 500;
    }
    .source {
      margin-top: 5px;
      font-size: 12.5px;
      color: #5C6056;
    }
    @media print {
      body { background: #FFFFFF; margin: 16px auto; }
    }
  </style>
</head>
<body>
  <header>
    <div class="brand">verity · Verified Study Sheet</div>
    <h1>${escapeHtml(workspaceName)}</h1>
    <div class="meta">${escapeHtml(date)} · ${run.claims.length} grounded study points</div>
  </header>
  <ul>${itemsHtml}</ul>
  <script>window.onload = function(){ window.print(); };</script>
</body>
</html>`);
  win.document.close();
}

export function exportFlashcardsAnkiCsv(
  workspaceName: string,
  cards: FlashcardRecord[]
): void {
  // Anki imports UTF-8 CSV directly: Front,Back,Tags
  const header = "Front,Back,Tags";
  const rows = cards.map((c) => {
    const backWithSource = `${c.back} (Source: ${c.source_doc_title})`;
    const tag = slugify(workspaceName);
    return [
      escapeCsvCell(c.front),
      escapeCsvCell(backWithSource),
      escapeCsvCell(tag),
    ].join(",");
  });

  // Prefix UTF-8 BOM so Excel and Anki both detect UTF-8 cleanly on Windows
  const csv = "\uFEFF" + [header, ...rows].join("\r\n") + "\r\n";
  triggerDownload(
    `${slugify(workspaceName)}-anki-flashcards.csv`,
    csv,
    "text/csv;charset=utf-8"
  );
}
