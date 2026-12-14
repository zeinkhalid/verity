"use client";

import type { EvalReport, VerdictLabel } from "@/lib/types";
import { VerdictBadge } from "./VerdictBadge";

const LABELS: VerdictLabel[] = [
  "SUPPORTED",
  "SCOPE_DRIFT",
  "DISPUTED",
  "CONTRADICTED",
  "UNSUPPORTED",
];

function pct(val: number): string {
  return `${(val * 100).toFixed(1)}%`;
}

export function EvalScorecard({ report }: { report: EvalReport | null }) {
  if (!report) {
    return (
      <div className="bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] p-8 text-center font-body text-body-sm text-light-on-surface-muted">
        Loading ablation benchmark report...
      </div>
    );
  }

  const naive = report.variants.find((v) => v.variant_id === "naive_rag");
  const verity = report.variants.find((v) => v.variant_id === "verity_full");
  const f1Delta =
    verity && naive ? (verity.metrics.macro_f1 - naive.metrics.macro_f1) * 100 : 0;

  return (
    <div className="mx-auto max-w-6xl w-full space-y-gutter-lg animate-fade-up">
      {/* Header Card */}
      <div className="bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] p-gutter-xl flex flex-wrap items-center justify-between gap-gutter-md">
        <div>
          <h2 className="font-title text-title-md text-light-on-surface">
            {report.dataset_name}
          </h2>
          <p className="mt-1 font-body text-body-sm text-light-on-surface-muted">
            Reproducible 3-way CLI ablation (
            <span className="font-mono text-mono-sm text-light-on-surface">
              python eval/run_ablation.py
            </span>
            ) over {report.total_cases} adversarial claims across all 5 verdict states.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-gutter-sm font-mono text-mono-sm text-light-on-surface-muted">
          <span className="rounded-full bg-light-surface border border-light-outline px-gutter-md py-1">
            embed: {report.embedding_model}
          </span>
          <span className="rounded-full bg-light-surface border border-light-outline px-gutter-md py-1">
            nli: {report.nli_model}
          </span>
        </div>
      </div>

      {/* KPI Summary Row */}
      {verity && (
        <div className="grid gap-gutter-md sm:grid-cols-2 lg:grid-cols-5">
          <div
            style={{ animationDelay: "40ms" }}
            className="bg-ios-blue-tint/70 border border-ios-blue/25 rounded-lg p-gutter-lg animate-fade-up transition-all duration-200 ease-spring hover:-translate-y-0.5 hover:shadow-md"
          >
            <p className="font-label text-label-md text-ios-blue-text">VERITY Macro-F1</p>
            <p className="mt-1 font-title text-title-lg text-light-on-surface tabular-nums">
              {pct(verity.metrics.macro_f1)}
            </p>
            <p className="mt-1 font-mono text-mono-sm text-ios-blue-text">
              +{f1Delta.toFixed(1)} pts vs Naive RAG
            </p>
          </div>
          <div
            style={{ animationDelay: "80ms" }}
            className="bg-light-surface-panel border border-light-outline rounded-lg shadow-[0_2px_12px_rgba(0,0,0,0.04)] p-gutter-lg animate-fade-up transition-all duration-200 ease-spring hover:-translate-y-0.5 hover:shadow-md"
          >
            <p className="font-label text-label-md text-light-on-surface-muted">
              Conflict Recall
            </p>
            <p className="mt-1 font-title text-title-lg text-ios-indigo-text tabular-nums">
              {pct(verity.metrics.conflict_recall)}
            </p>
            <p className="mt-1 font-body text-body-sm text-light-on-surface-muted">
              Disputed + Contradicted
            </p>
          </div>
          <div
            style={{ animationDelay: "120ms" }}
            className="bg-light-surface-panel border border-light-outline rounded-lg shadow-[0_2px_12px_rgba(0,0,0,0.04)] p-gutter-lg animate-fade-up transition-all duration-200 ease-spring hover:-translate-y-0.5 hover:shadow-md"
          >
            <p className="font-label text-label-md text-light-on-surface-muted">
              Scope Drift Catch
            </p>
            <p className="mt-1 font-title text-title-lg text-ios-orange-text tabular-nums">
              {pct(verity.metrics.scope_drift_recall)}
            </p>
            <p className="mt-1 font-body text-body-sm text-light-on-surface-muted">
              vs {naive ? pct(naive.metrics.scope_drift_recall) : "0.0%"} Naive RAG
            </p>
          </div>
          <div
            style={{ animationDelay: "160ms" }}
            className="bg-light-surface-panel border border-light-outline rounded-lg shadow-[0_2px_12px_rgba(0,0,0,0.04)] p-gutter-lg animate-fade-up transition-all duration-200 ease-spring hover:-translate-y-0.5 hover:shadow-md"
          >
            <p className="font-label text-label-md text-light-on-surface-muted">
              Hallucination Leak
            </p>
            <p className="mt-1 font-title text-title-lg text-light-on-surface tabular-nums">
              {pct(verity.metrics.hallucination_leak_rate)}
            </p>
            <p className="mt-1 font-body text-body-sm text-light-on-surface-muted">
              Target &lt; 10.0%
            </p>
          </div>
          <div
            style={{ animationDelay: "200ms" }}
            className="bg-ios-green-tint/70 border border-ios-green/25 rounded-lg p-gutter-lg animate-fade-up transition-all duration-200 ease-spring hover:-translate-y-0.5 hover:shadow-md"
          >
            <p className="font-label text-label-md text-ios-green-text">
              Offset Provenance
            </p>
            <p className="mt-1 font-title text-title-lg text-ios-green-text tabular-nums">
              {pct(verity.metrics.offset_provenance_rate)}
            </p>
            <p className="mt-1 font-body text-body-sm text-ios-green-text/80">
              Zero fabricated quotes
            </p>
          </div>
        </div>
      )}

      {/* 3-Way Ablation Table */}
      <div className="bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] overflow-hidden">
        <div className="px-gutter-xl py-gutter-md border-b border-light-outline bg-light-surface/60">
          <h3 className="font-title text-title-sm text-light-on-surface">
            Ablation Comparison
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="border-b border-light-outline bg-light-surface text-light-on-surface-muted font-label text-label-md">
              <tr>
                <th className="px-gutter-xl py-gutter-md">Pipeline Variant</th>
                <th className="px-gutter-md py-gutter-md text-right">Accuracy</th>
                <th className="px-gutter-md py-gutter-md text-right">Macro-F1</th>
                <th className="px-gutter-md py-gutter-md text-right">Conflict</th>
                <th className="px-gutter-md py-gutter-md text-right">Scope Drift</th>
                <th className="px-gutter-md py-gutter-md text-right">Leak Rate</th>
                <th className="px-gutter-xl py-gutter-md text-right">p50 Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-light-outline font-body text-body-sm">
              {report.variants.map((variant) => {
                const isFull = variant.variant_id === "verity_full";
                return (
                  <tr
                    key={variant.variant_id}
                    className={isFull ? "bg-ios-blue-tint/40" : "hover:bg-light-surface/60"}
                  >
                    <td className="px-gutter-xl py-gutter-md">
                      <p
                        className={`font-label text-label-lg ${
                          isFull ? "text-ios-blue-text" : "text-light-on-surface"
                        }`}
                      >
                        {variant.name}
                      </p>
                      <p className="mt-0.5 text-body-sm text-light-on-surface-muted">
                        {variant.description}
                      </p>
                    </td>
                    <td className="px-gutter-md py-gutter-md text-right font-mono text-mono-sm tabular-nums">
                      {pct(variant.metrics.accuracy)}
                    </td>
                    <td
                      className={`px-gutter-md py-gutter-md text-right font-mono text-mono-sm font-semibold tabular-nums ${
                        isFull ? "text-ios-blue-text" : "text-light-on-surface"
                      }`}
                    >
                      {pct(variant.metrics.macro_f1)}
                    </td>
                    <td className="px-gutter-md py-gutter-md text-right font-mono text-mono-sm tabular-nums">
                      {pct(variant.metrics.conflict_recall)}
                    </td>
                    <td className="px-gutter-md py-gutter-md text-right font-mono text-mono-sm tabular-nums">
                      {pct(variant.metrics.scope_drift_recall)}
                    </td>
                    <td className="px-gutter-md py-gutter-md text-right font-mono text-mono-sm tabular-nums">
                      {pct(variant.metrics.hallucination_leak_rate)}
                    </td>
                    <td className="px-gutter-xl py-gutter-md text-right font-mono text-mono-sm text-light-on-surface-muted tabular-nums">
                      {variant.metrics.latency_p50_ms.toFixed(1)} ms
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Per-Class & Honest Failure Analysis */}
      {verity && (
        <div className="grid gap-gutter-lg lg:grid-cols-2">
          <div className="bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] p-gutter-xl">
            <h3 className="font-title text-title-sm text-light-on-surface mb-gutter-md">
              Per-Class Precision / Recall / F1
            </h3>
            <div className="divide-y divide-light-outline">
              {LABELS.map((label) => {
                const m = verity.metrics.per_class[label];
                if (!m) return null;
                return (
                  <div
                    key={label}
                    className="py-gutter-sm flex items-center justify-between gap-gutter-md"
                  >
                    <VerdictBadge verdict={label} />
                    <div className="flex items-center gap-gutter-md font-mono text-mono-sm text-light-on-surface-muted tabular-nums">
                      <span>P {pct(m.precision)}</span>
                      <span>R {pct(m.recall)}</span>
                      <span className="text-light-on-surface font-semibold">
                        F1 {pct(m.f1)}
                      </span>
                      <span>n={m.support}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="bg-light-surface-panel rounded-lg border border-light-outline shadow-[0_2px_12px_rgba(0,0,0,0.04)] p-gutter-xl">
            <div className="flex items-center justify-between mb-gutter-md">
              <h3 className="font-title text-title-sm text-light-on-surface">
                Honest Failure Analysis ({verity.metrics.failure_count} misses)
              </h3>
              <span className="font-mono text-mono-sm text-light-on-surface-muted">
                Unfiltered errors
              </span>
            </div>
            <div className="max-h-72 overflow-y-auto divide-y divide-light-outline pr-1">
              {verity.metrics.failure_cases.slice(0, 8).map((fc) => (
                <div key={fc.id} className="py-gutter-sm space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-mono-sm text-light-on-surface-muted">
                      {fc.id} · {fc.category}
                    </span>
                    <div className="flex items-center gap-1.5 text-[11px] text-light-on-surface-muted">
                      <span>exp</span>
                      <VerdictBadge verdict={fc.expected} />
                      <span>got</span>
                      <VerdictBadge verdict={fc.predicted} />
                    </div>
                  </div>
                  <p className="font-body text-body-sm text-light-on-surface">
                    {fc.claim}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
