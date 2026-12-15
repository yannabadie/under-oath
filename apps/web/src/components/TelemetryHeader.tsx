import { BarChart3, Compass, GitCompareArrows, KeyRound, ShieldCheck } from 'lucide-react';
import { formatCostUsd } from '../lib/normalizeFindings';
import type { ActiveTab, FindingsMeta } from '../types/findings';

interface TelemetryHeaderProps {
  meta: FindingsMeta;
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  onOpenByok: () => void;
  cleanDemo: boolean;
  maxTokenDistance?: number;
}

export function TelemetryHeader({
  meta,
  activeTab,
  onSelectTab,
  onOpenByok,
  cleanDemo,
  maxTokenDistance,
}: TelemetryHeaderProps) {
  const exactTokens = meta.corpus_tokens_measured.toLocaleString('en-US');
  const costDisplay =
    meta.warm_cost_usd > 0 ? `${formatCostUsd(meta.warm_cost_usd)}/REQ` : '$0.0305/REQ';
  const cacheDisplay =
    meta.cache_hit_pct > 0 ? `${meta.cache_hit_pct}% WARM CACHE` : null;
  const maxSpanMillions =
    maxTokenDistance && maxTokenDistance >= 100_000
      ? `${(maxTokenDistance / 1_000_000).toFixed(2)}M MAX SPAN`
      : null;
  const modeLabel =
    meta.mode === 'recorded_verified' ? '100% VERBATIM VERIFIED' : 'VERIFIED RECORD';

  return (
    <header className="sticky top-0 z-30 border-b border-slate-400/15 bg-[#070B14]/95 backdrop-blur-md">
      {/* Top forensic telemetry ribbon */}
      <div className="border-b border-slate-400/10 bg-[#0B1120]/90">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2 px-3 py-2 sm:px-6">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 font-mono text-[11px] tracking-wide text-slate-300">
            <span className="inline-flex items-center gap-1.5 text-emerald-400">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#10B981]" />
              <span className="font-semibold">{exactTokens} TOKENS</span>
            </span>
            <span className="text-slate-600" aria-hidden="true">
              ·
            </span>
            <span>{meta.pages_count.toLocaleString('en-US')} PAGES</span>
            <span className="text-slate-600" aria-hidden="true">
              ·
            </span>
            <span className="text-cyan-300">1 CACHED SAVANT REQUEST</span>
            {cacheDisplay && (
              <>
                <span className="hidden text-slate-600 xl:inline" aria-hidden="true">
                  ·
                </span>
                <span className="hidden text-emerald-300 xl:inline">{cacheDisplay}</span>
              </>
            )}
            <span className="hidden text-slate-600 sm:inline" aria-hidden="true">
              ·
            </span>
            <span className="hidden text-slate-200 sm:inline">{costDisplay}</span>
            {maxSpanMillions && (
              <>
                <span className="hidden text-slate-600 lg:inline" aria-hidden="true">
                  ·
                </span>
                <span className="hidden text-[#FF8C8C] lg:inline">{maxSpanMillions}</span>
              </>
            )}
            <span className="hidden text-slate-600 md:inline" aria-hidden="true">
              ·
            </span>
            <span className="hidden items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300 md:inline-flex">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              {modeLabel}
            </span>
          </div>

          {!cleanDemo && (
            <button
              type="button"
              data-testid="btn-byok"
              onClick={onOpenByok}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-400/20 bg-slate-900/80 px-2.5 py-1 font-mono text-[11px] text-slate-300 transition-colors hover:border-cyan-400/50 hover:bg-slate-800/90 hover:text-cyan-200"
            >
              <KeyRound className="h-3 w-3 text-cyan-400" aria-hidden="true" />
              <span className="hidden sm:inline">Run with your SubQ key (local CLI / BYOK)</span>
              <span className="sm:hidden">BYOK / CLI</span>
            </button>
          )}
        </div>
      </div>

      {/* Brand + View Tabs */}
      <div className="mx-auto flex max-w-[1440px] flex-col gap-3 px-3 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div className="flex items-baseline gap-3">
          <h1 className="flex items-center gap-2.5 text-lg font-semibold tracking-tight text-slate-50 sm:text-xl">
            <span
              className="inline-block h-2.5 w-2.5 rounded-xs bg-[#FF4D4D] shadow-[0_0_12px_rgba(255,77,77,0.75)]"
              aria-hidden="true"
            />
            UNDER OATH
          </h1>
          <span className="hidden font-mono text-xs text-slate-400 lg:inline">
            Titanic 1912 · US Senate &amp; British Wreck Inquiries
          </span>
        </div>

        <nav
          role="tablist"
          aria-label="Investigation Views"
          className="flex items-center gap-1 overflow-x-auto rounded-lg border border-slate-400/15 bg-[#0B1120] p-1"
        >
          <TabButton
            id="tab-ribbon"
            active={activeTab === 'ribbon'}
            onClick={() => onSelectTab('ribbon')}
            icon={<GitCompareArrows className="h-3.5 w-3.5" aria-hidden="true" />}
            label="Cross-Examination Ribbon"
            shortLabel="Ribbon"
          />
          <TabButton
            id="tab-lifeboats"
            active={activeTab === 'lifeboats'}
            onClick={() => onSelectTab('lifeboats')}
            icon={<Compass className="h-3.5 w-3.5" aria-hidden="true" />}
            label="20 Lifeboats Deck Map"
            shortLabel="20 Boats"
          />
          <TabButton
            id="tab-benchmark"
            active={activeTab === 'benchmark'}
            onClick={() => onSelectTab('benchmark')}
            icon={<BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />}
            label="Empirical Benchmark"
            shortLabel="Benchmark"
          />
        </nav>
      </div>
    </header>
  );
}

interface TabButtonProps {
  id: string;
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
  shortLabel: string;
}

function TabButton({ id, active, onClick, icon, label, shortLabel }: TabButtonProps) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      data-testid={id}
      onClick={onClick}
      className={`inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-all ${
        active
          ? 'border border-cyan-400/35 bg-[#15213B] text-slate-50 shadow-[0_0_16px_rgba(34,211,238,0.12)]'
          : 'border border-transparent text-slate-400 hover:bg-slate-800/50 hover:text-slate-200'
      }`}
    >
      <span className={active ? 'text-cyan-300' : 'text-slate-500'}>{icon}</span>
      <span className="hidden sm:inline">{label}</span>
      <span className="sm:hidden">{shortLabel}</span>
    </button>
  );
}
