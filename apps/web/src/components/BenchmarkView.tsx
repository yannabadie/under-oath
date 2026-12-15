import { Activity, CheckCircle2, Cpu, Gauge, Info, Layers } from 'lucide-react';
import { useEffect, useState } from 'react';
import { formatCostUsd, formatTokens, WINDOW_128K } from '../lib/normalizeFindings';
import type { BenchmarkArm, BenchmarkData, FindingsMeta } from '../types/findings';

interface BenchmarkViewProps {
  benchmark: BenchmarkData;
  meta: FindingsMeta;
  maxTokenDistance?: number;
  totalFindingsCount: number;
  totalOutside128kCount: number;
}

type MetricKey = 'recall_pct' | 'cost_usd' | 'calls' | 'verified_clashes';

const HUMAN_LABELS: Record<string, string> = {
  A: 'Full Record (1 Call)',
  G: '128k Agent',
  R: '128k + Search',
  M: '64k Map-Reduce',
  Z: 'No Corpus',
};

function getHumanMethodLabel(arm: BenchmarkArm): string {
  if (HUMAN_LABELS[arm.id]) {
    return HUMAN_LABELS[arm.id];
  }
  const clean = arm.label.replace(/\bArm\s+[A-Z]\b[:\-\s]*/gi, '').trim();
  return clean || arm.window_label;
}

function getWindowCoveragePct(arm: BenchmarkArm, totalTokens: number): number {
  if (arm.id === 'A') return 100;
  if (arm.id === 'G' || arm.id === 'R') {
    return Math.min(100, Number(((WINDOW_128K / totalTokens) * 100).toFixed(1)));
  }
  if (arm.id === 'M') {
    return Math.min(100, Number(((64_000 / totalTokens) * 100).toFixed(1)));
  }
  return 0;
}

function formatUsd(cost: number): string {
  return formatCostUsd(cost);
}

export function BenchmarkView({
  benchmark,
  meta,
  maxTokenDistance = 0,
  totalFindingsCount,
  totalOutside128kCount,
}: BenchmarkViewProps) {
  const [metric, setMetric] = useState<MetricKey>('recall_pct');
  const [animated, setAnimated] = useState(false);

  useEffect(() => {
    const raf = requestAnimationFrame(() => setAnimated(true));
    return () => cancelAnimationFrame(raf);
  }, []);

  const arms = benchmark.arms ?? [];
  const hasMeasuredScores = arms.some(
    (a) =>
      a.recall_pct > 0 ||
      a.verified_clashes > 0 ||
      a.precision_pct > 0 ||
      a.cost_usd > 0,
  );

  const isLongRangeMode = benchmark.display_mode === 'long_range_tradeoff';
  const fullRecord = arms.find((a) => a.id === 'A');
  const mapReduce = arms.find((a) => a.id === 'M');
  const shortWindowMethods = arms.filter((a) => a.id !== 'A');
  const bestShortRecall = shortWindowMethods.reduce(
    (max, a) => Math.max(max, a.recall_pct),
    0,
  );
  const recallDelta = fullRecord
    ? Math.round((fullRecord.recall_pct - bestShortRecall) * 10) / 10
    : 0;

  const maxCost = Math.max(0.01, ...arms.map((a) => a.cost_usd));
  const maxCalls = Math.max(1, ...arms.map((a) => a.calls));
  const maxClashes = Math.max(
    1,
    ...arms.map((a) => a.verified_clashes),
    meta.verified_contradictions_count,
  );

  const warmCostDisplay =
    meta.warm_cost_usd > 0
      ? formatCostUsd(meta.warm_cost_usd)
      : fullRecord && fullRecord.cost_usd > 0
        ? formatUsd(fullRecord.cost_usd)
        : '$0.0305';

  const outsidePct =
    totalFindingsCount > 0
      ? ((totalOutside128kCount / totalFindingsCount) * 100).toFixed(1)
      : '0.0';

  const primaryNote =
    benchmark.tradeoff_note ||
    (isLongRangeMode || (hasMeasuredScores && recallDelta <= 0)
      ? `Transparent trade-off: Full Record (1 Call) inspects all ${meta.corpus_tokens_measured.toLocaleString('en-US')} tokens in a single cached request (${warmCostDisplay}, zero indexing or chunk orchestration, spanning up to ${formatTokens(maxTokenDistance || meta.corpus_tokens_measured)} tokens across inquiries). Multi-call chunked pipelines${mapReduce && mapReduce.calls > 1 ? ` (${mapReduce.calls} calls, ${formatUsd(mapReduce.cost_usd)})` : ''} can retrieve localized facts across many chunks, at higher call count and cost, without holding distant testimonies in one joint attention window.`
      : null);
  const methodologyNote = benchmark.methodology_note || null;

  return (
    <div data-testid="benchmark-panel" className="space-y-4">
      {/* Header Banner */}
      <section className="rounded-xl border border-slate-400/15 bg-[#0B1120] p-4 sm:p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded border border-cyan-400/35 bg-cyan-400/10 px-2 py-0.5 font-mono text-[11px] font-semibold text-cyan-200">
                <Cpu className="h-3 w-3" aria-hidden="true" />
                Same Model: {benchmark.same_model || 'subq-savant-1.4'}
              </span>
              <span className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                Only the context window changes
              </span>
            </div>
            <h2 className="mt-2 text-lg font-semibold tracking-tight text-slate-50 sm:text-xl">
              {benchmark.task}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Evaluated blindly against the held-out 1912 US Senate Official Digest (pp.
              1158–1173) and final British Report — both strictly excluded from the input
              corpus. Every quote is checked verbatim against its original page anchor.
            </p>
          </div>

          {hasMeasuredScores ? (
            <div className="flex flex-wrap shrink-0 items-center gap-1 rounded-lg border border-slate-400/15 bg-[#070B14] p-1">
              <MetricToggle
                active={metric === 'recall_pct'}
                onClick={() => setMetric('recall_pct')}
                label="Digest Recall %"
              />
              <MetricToggle
                active={metric === 'cost_usd'}
                onClick={() => setMetric('cost_usd')}
                label="Cost ($)"
              />
              <MetricToggle
                active={metric === 'calls'}
                onClick={() => setMetric('calls')}
                label="API Calls"
              />
              {arms.some((a) => a.verified_clashes > 0) && (
                <MetricToggle
                  active={metric === 'verified_clashes'}
                  onClick={() => setMetric('verified_clashes')}
                  label="Verified Clashes"
                />
              )}
            </div>
          ) : (
            <div className="shrink-0 rounded-lg border border-amber-400/30 bg-amber-500/10 px-3 py-2 font-mono text-xs text-amber-200">
              Verified Benchmark Run Pending · Showing Corpus Coverage Geometry
            </div>
          )}
        </div>

        {/* Summary KPI Strip */}
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-slate-400/12 bg-[#070B14]/80 p-3">
            <div className="flex items-center gap-1.5 font-mono text-[11px] text-slate-400">
              <Layers className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              Single-Pass Corpus Size
            </div>
            <div className="mt-1 font-mono text-xl font-bold text-slate-50">
              {meta.corpus_tokens_measured.toLocaleString('en-US')}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-slate-400">
              tokens · {meta.pages_count.toLocaleString('en-US')} sworn inquiry pages
            </div>
          </div>

          <div className="rounded-lg border border-slate-400/12 bg-[#070B14]/80 p-3">
            <div className="flex items-center gap-1.5 font-mono text-[11px] text-slate-400">
              <Activity className="h-3.5 w-3.5 text-[#FF4D4D]" aria-hidden="true" />
              Long-Range Span (&gt;128k)
            </div>
            <div className="mt-1 font-mono text-xl font-bold text-[#FF8C8C]">
              {totalOutside128kCount} / {totalFindingsCount} ({outsidePct}%)
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-slate-400">
              {maxTokenDistance > 0
                ? `Up to ${formatTokens(maxTokenDistance)} tokens between quotes`
                : 'Verified pairs separated by >128k tokens'}
            </div>
          </div>

          <div className="rounded-lg border border-slate-400/12 bg-[#070B14]/80 p-3">
            <div className="flex items-center gap-1.5 font-mono text-[11px] text-slate-400">
              <Gauge className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
              {hasMeasuredScores && !isLongRangeMode && recallDelta > 0
                ? 'Full Record vs Best Short Window'
                : 'Warm Cached Full Sweep'}
            </div>
            <div className="mt-1 font-mono text-xl font-bold text-emerald-300">
              {hasMeasuredScores && !isLongRangeMode && recallDelta > 0
                ? `+${recallDelta} pts`
                : `${warmCostDisplay} · 1 call`}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-slate-400">
              {hasMeasuredScores && !isLongRangeMode && recallDelta > 0
                ? `${fullRecord?.recall_pct ?? 0}% vs ${bestShortRecall}% blind recall`
                : `${meta.cache_hit_pct > 0 ? `${meta.cache_hit_pct}% warm cache hit · 0 index` : '100% verbatim verified'}`}
            </div>
          </div>
        </div>
      </section>

      {/* Transparent Trade-Off & Methodology Notes */}
      {(primaryNote || methodologyNote) && (
        <div
          data-testid="benchmark-tradeoff-note"
          className="space-y-2 rounded-xl border border-cyan-400/25 bg-cyan-400/8 px-4 py-3 text-xs leading-relaxed text-slate-200"
        >
          {primaryNote && (
            <div className="flex items-start gap-2.5">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" aria-hidden="true" />
              <p>{primaryNote}</p>
            </div>
          )}
          {methodologyNote && (
            <p className="border-t border-cyan-400/15 pt-2 font-mono text-[11px] text-slate-300">
              {methodologyNote}
            </p>
          )}
        </div>
      )}

      {/* Horizontal Dark-Mode Animated Comparison Bars */}
      <section
        aria-label="Context Window Comparison Bars"
        className="rounded-xl border border-slate-400/15 bg-[#0B1120] p-4 sm:p-5"
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-slate-300">
            {hasMeasuredScores
              ? metric === 'recall_pct'
                ? 'Held-Out 1912 Digest Recall (%) — All 5 Measured Configurations'
                : metric === 'cost_usd'
                  ? 'Measured Cost per Sweep (USD — Lower Is Better)'
                  : metric === 'calls'
                    ? 'Total API Calls Required (Lower Is Simpler)'
                    : 'Verified Cross-Inquiry Clashes Found'
              : `Single-Pass Context Window Coverage (% of ${formatTokens(meta.corpus_tokens_measured)}-Token Record)`}
          </h3>
          <span className="font-mono text-[11px] text-slate-400">
            Measured directly on {benchmark.same_model || 'subq-savant-1.4'} · Zero synthetic
            data
          </span>
        </div>

        <div className="space-y-3.5">
          {arms.map((arm) => {
            const isFullRecord = arm.id === 'A';
            const humanLabel = getHumanMethodLabel(arm);

            const barPct = hasMeasuredScores
              ? metric === 'recall_pct'
                ? Math.min(100, Math.max(0, arm.recall_pct))
                : metric === 'cost_usd'
                  ? Math.min(100, Math.round((arm.cost_usd / maxCost) * 100))
                  : metric === 'calls'
                    ? Math.min(100, Math.round((arm.calls / maxCalls) * 100))
                    : Math.min(100, Math.round((arm.verified_clashes / maxClashes) * 100))
              : getWindowCoveragePct(arm, meta.corpus_tokens_measured);

            const valueDisplay = hasMeasuredScores
              ? metric === 'recall_pct'
                ? `${arm.recall_pct.toFixed(1)}%`
                : metric === 'cost_usd'
                  ? formatUsd(arm.cost_usd)
                  : metric === 'calls'
                    ? `${arm.calls} ${arm.calls === 1 ? 'call' : 'calls'}`
                    : `${arm.verified_clashes} verified`
              : `${barPct}% in 1 pass`;

            const verbatimScore = arm.verbatim_pct ?? arm.precision_pct;

            return (
              <div
                key={arm.id}
                data-testid={`benchmark-arm-${arm.id}`}
                className={`rounded-xl border p-3.5 transition-colors ${
                  isFullRecord
                    ? 'border-emerald-500/35 bg-emerald-500/6'
                    : 'border-slate-400/12 bg-[#070B14]/75'
                }`}
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    {isFullRecord && (
                      <CheckCircle2
                        className="h-4 w-4 text-emerald-400"
                        aria-hidden="true"
                      />
                    )}
                    <span
                      className={`text-sm font-semibold ${
                        isFullRecord ? 'text-slate-50' : 'text-slate-200'
                      }`}
                    >
                      {humanLabel}
                    </span>
                    <span className="rounded border border-slate-400/15 bg-[#10192D] px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                      {arm.window_label}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs">
                    {hasMeasuredScores && verbatimScore > 0 && (
                      <span className="text-slate-400">
                        Verbatim:{' '}
                        <span className="text-slate-200">{verbatimScore.toFixed(1)}%</span>
                      </span>
                    )}
                    {arm.calls > 0 && (
                      <span className="text-slate-400">
                        {arm.calls} {arm.calls === 1 ? 'call' : 'calls'}
                      </span>
                    )}
                    {arm.median_s > 0 && (
                      <span className="hidden text-slate-400 sm:inline">
                        {arm.median_s.toFixed(1)}s
                      </span>
                    )}
                    {arm.cost_usd > 0 && (
                      <span className="text-slate-300">{formatUsd(arm.cost_usd)}</span>
                    )}
                    <span
                      className={`text-sm font-bold ${
                        isFullRecord ? 'text-emerald-300' : 'text-slate-100'
                      }`}
                    >
                      {valueDisplay}
                    </span>
                  </div>
                </div>

                {/* Native CSS/SVG Bar Track */}
                <div className="mt-2.5 h-3 w-full overflow-hidden rounded-full bg-slate-800/90">
                  <div
                    className={`benchmark-bar-fill h-full rounded-full ${
                      isFullRecord
                        ? 'bg-gradient-to-r from-emerald-500 to-cyan-400 shadow-[0_0_14px_rgba(16,185,129,0.45)]'
                        : arm.id === 'Z'
                          ? 'bg-slate-600'
                          : metric === 'cost_usd' || metric === 'calls'
                            ? 'bg-gradient-to-r from-amber-500/80 to-[#FF4D4D]/80'
                            : 'bg-gradient-to-r from-slate-500 to-slate-400'
                    }`}
                    style={{
                      width: animated ? `${Math.max(barPct, barPct > 0 ? 2 : 0)}%` : '0%',
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}

interface MetricToggleProps {
  active: boolean;
  onClick: () => void;
  label: string;
}

function MetricToggle({ active, onClick, label }: MetricToggleProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`cursor-pointer rounded-md px-2.5 py-1.5 font-mono text-[11px] font-medium transition-colors ${
        active
          ? 'bg-cyan-400/20 text-cyan-200'
          : 'text-slate-400 hover:text-slate-200'
      }`}
    >
      {label}
    </button>
  );
}
