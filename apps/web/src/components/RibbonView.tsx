import { EyeOff, Filter, Layers, Search, Sparkles } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import {
  formatTokens,
  getRelationStrokeColor,
  isDiscrepancy,
  isTemporalShift,
  matchesTopicFilter,
  resolveFlagshipArcTestIds,
  WINDOW_128K,
} from '../lib/normalizeFindings';
import type { Contradiction, FindingsDataset, TopicFilter } from '../types/findings';
import { ContradictionInspector } from './ContradictionInspector';

interface RibbonViewProps {
  dataset: FindingsDataset;
  selectedId: string;
  onSelectContradiction: (id: string) => void;
  compare128k: boolean;
  onToggle128k: () => void;
  topicFilter: TopicFilter;
  onChangeTopicFilter: (filter: TopicFilter) => void;
  reportOpen: boolean;
  onToggleReport: () => void;
}

const SVG_WIDTH = 1120;
const SVG_HEIGHT = 238;
const TRACK_LEFT = 36;
const TRACK_RIGHT = 1084;
const TRACK_WIDTH = TRACK_RIGHT - TRACK_LEFT;
const TRACK_Y = 184;
const TRACK_HEIGHT = 20;

export function RibbonView({
  dataset,
  selectedId,
  onSelectContradiction,
  compare128k,
  onToggle128k,
  topicFilter,
  onChangeTopicFilter,
  reportOpen,
  onToggleReport,
}: RibbonViewProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const totalTokens = dataset.meta.corpus_tokens_measured;

  const flagshipTestIds = useMemo(
    () => resolveFlagshipArcTestIds(dataset.contradictions),
    [dataset.contradictions],
  );

  const filteredContradictions = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return dataset.contradictions.filter((c) => {
      if (!matchesTopicFilter(c, topicFilter)) return false;
      if (!q) return true;
      const hay =
        `${c.headline} ${c.topic} ${c.claim_a.witness_name} ${c.claim_b.witness_name} ${c.claim_a.quote} ${c.claim_b.quote}`.toLowerCase();
      return hay.includes(q);
    });
  }, [dataset.contradictions, topicFilter, searchQuery]);

  const activeContradiction: Contradiction | undefined =
    filteredContradictions.find((c) => c.id === selectedId) ??
    filteredContradictions[0] ??
    dataset.contradictions[0];

  const outsideCountFiltered = filteredContradictions.filter((c) => c.outside_128k).length;
  const totalCountFiltered = filteredContradictions.length;
  const outsidePctFiltered =
    totalCountFiltered > 0
      ? ((outsideCountFiltered / totalCountFiltered) * 100).toFixed(1)
      : '0.0';

  const directCount = useMemo(
    () =>
      dataset.contradictions.filter((c) => !isTemporalShift(c) && !isDiscrepancy(c))
        .length,
    [dataset.contradictions],
  );
  const discrepancyCount = useMemo(
    () => dataset.contradictions.filter((c) => isDiscrepancy(c)).length,
    [dataset.contradictions],
  );
  const temporalCount = useMemo(
    () => dataset.contradictions.filter((c) => isTemporalShift(c)).length,
    [dataset.contradictions],
  );

  // Keyboard navigation across visible clashes
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement ||
        filteredContradictions.length < 2
      ) {
        return;
      }
      if (e.key === 'ArrowRight' || e.key === ']') {
        const idx = filteredContradictions.findIndex(
          (c) => c.id === activeContradiction?.id,
        );
        const next = filteredContradictions[(idx + 1) % filteredContradictions.length];
        if (next) onSelectContradiction(next.id);
      } else if (e.key === 'ArrowLeft' || e.key === '[') {
        const idx = filteredContradictions.findIndex(
          (c) => c.id === activeContradiction?.id,
        );
        const prev =
          filteredContradictions[
            (idx - 1 + filteredContradictions.length) % filteredContradictions.length
          ];
        if (prev) onSelectContradiction(prev.id);
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [filteredContradictions, activeContradiction, onSelectContradiction]);

  const tokenToX = (offset: number): number => {
    const clamped = Math.max(0, Math.min(totalTokens, offset));
    return TRACK_LEFT + (clamped / totalTokens) * TRACK_WIDTH;
  };

  // Determine inquiry boundary between US and UK segments
  const inquirySplitX = useMemo(() => {
    const ukWitnesses = dataset.witnesses.filter((w) => w.inquiry === 'UK');
    if (ukWitnesses.length > 0) {
      const minUk = Math.min(...ukWitnesses.map((w) => w.token_start));
      return tokenToX(minUk);
    }
    return TRACK_LEFT + TRACK_WIDTH * 0.45;
  }, [dataset.witnesses, totalTokens]);

  const window128kWidthPx = Math.max(24, (WINDOW_128K / totalTokens) * TRACK_WIDTH);
  const window128kX = activeContradiction
    ? Math.min(
        TRACK_RIGHT - window128kWidthPx,
        Math.max(
          TRACK_LEFT,
          tokenToX(
            Math.min(
              activeContradiction.claim_a.token_offset,
              activeContradiction.claim_b.token_offset,
            ),
          ) - 8,
        ),
      )
    : TRACK_LEFT + 32;

  // Render active arc last in SVG paint order so it always shines cleanly on top of all 54 arcs
  const orderedArcs = useMemo(() => {
    const activeId = activeContradiction?.id;
    return [
      ...filteredContradictions.filter((c) => c.id !== activeId),
      ...filteredContradictions.filter((c) => c.id === activeId),
    ];
  }, [filteredContradictions, activeContradiction]);

  const denseMode = filteredContradictions.length > 16;

  return (
    <div className="space-y-4">
      {/* Control Strip: Filters + Killer 128k Window Switch */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-400/15 bg-[#0B1120] p-3.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 inline-flex items-center gap-1 font-mono text-[11px] uppercase tracking-wider text-slate-400">
            <Filter className="h-3 w-3" aria-hidden="true" />
            Filter
          </span>
          <FilterPill
            testId="filter-all"
            active={topicFilter === 'all'}
            onClick={() => onChangeTopicFilter('all')}
            label={`All (${dataset.contradictions.length})`}
          />
          <FilterPill
            testId="filter-breakup"
            active={topicFilter === 'breakup'}
            onClick={() => onChangeTopicFilter('breakup')}
            label="Hull Break-Up"
          />
          <FilterPill
            testId="filter-boat-c"
            active={topicFilter === 'boat-c'}
            onClick={() => onChangeTopicFilter('boat-c')}
            label="Lifeboat C"
          />
          <FilterPill
            testId="filter-transfers"
            active={topicFilter === 'transfers'}
            onClick={() => onChangeTopicFilter('transfers')}
            label={`Transfers (${temporalCount})`}
          />
          <FilterPill
            testId="filter-direct"
            active={topicFilter === 'direct'}
            onClick={() => onChangeTopicFilter('direct')}
            label={`Direct (${directCount})`}
          />
          <FilterPill
            testId="filter-discrepancy"
            active={topicFilter === 'discrepancy'}
            onClick={() => onChangeTopicFilter('discrepancy')}
            label={`Discrepancy (${discrepancyCount})`}
          />
        </div>

        {/* KILLER 128K WINDOW SWITCH */}
        <button
          type="button"
          role="switch"
          aria-checked={compare128k}
          data-testid="toggle-128k"
          onClick={onToggle128k}
          className={`inline-flex shrink-0 cursor-pointer items-center justify-between gap-3 rounded-lg border px-3.5 py-2 text-xs font-semibold transition-all ${
            compare128k
              ? 'border-[#FF4D4D]/60 bg-[#FF4D4D]/15 text-[#FF9B9B] shadow-[0_0_24px_rgba(255,77,77,0.22)]'
              : 'border-cyan-400/35 bg-[#10192D] text-slate-100 hover:border-cyan-400/60 hover:bg-[#15213B]'
          }`}
        >
          <span className="inline-flex items-center gap-2 font-mono">
            {compare128k ? (
              <EyeOff className="h-3.5 w-3.5 text-[#FF4D4D]" aria-hidden="true" />
            ) : (
              <Layers className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
            )}
            Compare: 128k Window
          </span>
          <span
            className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors ${
              compare128k ? 'bg-[#FF4D4D]' : 'bg-slate-700'
            }`}
            aria-hidden="true"
          >
            <span
              className={`inline-block h-3.5 w-3.5 rounded-full bg-white transition-transform duration-200 ${
                compare128k ? 'translate-x-[18px]' : 'translate-x-[3px]'
              }`}
            />
          </span>
        </button>
      </div>

      {/* Honest 128k Window Banner when switched ON */}
      {compare128k && (
        <div
          data-testid="banner-128k"
          role="status"
          className="animate-panel-enter flex flex-col gap-2 rounded-xl border border-[#FF4D4D]/40 bg-[#FF4D4D]/10 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-center gap-2.5 text-xs sm:text-sm">
            <EyeOff className="h-4 w-4 shrink-0 text-[#FF4D4D]" aria-hidden="true" />
            <p className="font-medium text-slate-100">
              No single 128k window contains both quotes —{' '}
              <strong className="font-mono text-[#FF7878]">
                {outsideCountFiltered} of {totalCountFiltered} clashes go dark (
                {outsidePctFiltered}%)
              </strong>
            </p>
          </div>
          <span className="font-mono text-[11px] text-slate-300">
            128k window covers only{' '}
            <strong className="text-amber-300">
              {((WINDOW_128K / totalTokens) * 100).toFixed(1)}%
            </strong>{' '}
            of the {formatTokens(totalTokens)}-token record
          </span>
        </div>
      )}

      {/* Main Cross-Examination Ribbon Visualization */}
      <section
        aria-label="Full-Corpus Cross-Examination Ribbon"
        className="bg-forensic-grid relative overflow-hidden rounded-xl border border-slate-400/15 bg-[#0B1120] p-3 sm:p-5"
      >
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs text-slate-300">
            <Sparkles className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
            <span className="font-medium text-slate-100">
              Cross-Examination Ribbon ({filteredContradictions.length} verified pairs ·{' '}
              {dataset.witnesses.length} witnesses)
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-slate-400">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#FF4D4D]" />
              Direct ({directCount})
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#F59E0B]" />
              Discrepancy ({discrepancyCount})
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#22D3EE]" />
              Different Moments ({temporalCount})
            </span>
          </div>
        </div>

        {/* SVG Ribbon (scales smoothly across desktop & mobile) */}
        <div className="w-full overflow-x-auto pb-1">
          <svg
            viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
            className="h-auto min-w-[640px] w-full select-none"
            role="group"
            aria-label="Arc diagram linking diverging sworn testimonies across US Senate and British Inquiries"
          >
            <defs>
              <filter id="glow-clash" x="-20%" y="-20%" width="140%" height="140%">
                <feGaussianBlur stdDeviation="3.5" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
              <filter id="glow-shift" x="-20%" y="-20%" width="140%" height="140%">
                <feGaussianBlur stdDeviation="3" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
              <linearGradient id="us-track" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#1E293B" />
                <stop offset="100%" stopColor="#172554" />
              </linearGradient>
              <linearGradient id="uk-track" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#1E293B" />
                <stop offset="100%" stopColor="#3B2314" />
              </linearGradient>
            </defs>

            {/* Inquiry Headers */}
            <text
              x={TRACK_LEFT}
              y={22}
              fill="#94A3B8"
              fontSize="11"
              fontFamily="JetBrains Mono, monospace"
              fontWeight="600"
              letterSpacing="0.08em"
            >
              US SENATE INQUIRY · 1912
            </text>
            <text
              x={TRACK_RIGHT}
              y={22}
              textAnchor="end"
              fill="#94A3B8"
              fontSize="11"
              fontFamily="JetBrains Mono, monospace"
              fontWeight="600"
              letterSpacing="0.08em"
            >
              BRITISH WRECK INQUIRY · 1912
            </text>

            {/* Inquiry boundary divider */}
            <line
              x1={inquirySplitX}
              y1={28}
              x2={inquirySplitX}
              y2={TRACK_Y + TRACK_HEIGHT + 16}
              stroke="rgba(148,163,184,0.22)"
              strokeDasharray="4 4"
              strokeWidth="1"
            />
            <text
              x={inquirySplitX}
              y={22}
              textAnchor="middle"
              fill="#94A3B8"
              fontSize="10"
              fontFamily="JetBrains Mono, monospace"
            >
              INQUIRY BOUNDARY
            </text>

            {/* 128k Window Overlay Bracket (visible when Compare: 128k Window is ON) */}
            {compare128k && (
              <g className="transition-all duration-300">
                <rect
                  x={window128kX}
                  y={36}
                  width={window128kWidthPx}
                  height={TRACK_Y - 36 + TRACK_HEIGHT}
                  rx={4}
                  fill="rgba(245, 158, 11, 0.09)"
                  stroke="rgba(245, 158, 11, 0.65)"
                  strokeWidth="1.25"
                  strokeDasharray="4 3"
                />
                <text
                  x={window128kX + window128kWidthPx / 2}
                  y={49}
                  textAnchor="middle"
                  fill="#FCD34D"
                  fontSize="10"
                  fontFamily="JetBrains Mono, monospace"
                  fontWeight="600"
                >
                  128k
                </text>
              </g>
            )}

            {/* Luminous Contradiction, Discrepancy & Temporal Shift Arcs */}
            {orderedArcs.map((c, index) => {
              const x1 = tokenToX(c.claim_a.token_offset);
              const x2 = tokenToX(c.claim_b.token_offset);
              const midX = (x1 + x2) / 2;
              const span = Math.abs(x2 - x1);
              const arcPeak = Math.min(
                142,
                Math.max(36, 30 + span * 0.14 + (index % 5) * 6),
              );
              const controlY = TRACK_Y - arcPeak;
              const pathD = `M ${x1} ${TRACK_Y} Q ${midX} ${controlY} ${x2} ${TRACK_Y}`;

              const isSelected = activeContradiction?.id === c.id;
              const temporal = isTemporalShift(c);
              const strokeColor = getRelationStrokeColor(c);
              const goesDark = compare128k && c.outside_128k;

              const baseIdleOpacity = denseMode ? 0.24 : 0.48;
              const opacity = goesDark
                ? 0.08
                : isSelected
                  ? 1
                  : compare128k
                    ? 0.88
                    : baseIdleOpacity;
              const strokeWidth =
                isSelected && !goesDark
                  ? 3.4
                  : goesDark
                    ? 1.15
                    : denseMode
                      ? 1.45
                      : 2.0;
              const testId = flagshipTestIds.get(c.id) ?? `arc-${c.id}`;

              return (
                <g
                  key={c.id}
                  data-testid={testId}
                  role="button"
                  tabIndex={0}
                  aria-label={`${c.headline} (${formatTokens(c.token_distance)} tok apart)`}
                  aria-pressed={isSelected}
                  onClick={() => onSelectContradiction(c.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectContradiction(c.id);
                    }
                  }}
                  className="cursor-pointer focus:outline-none"
                >
                  {/* Wide hit target for effortless click */}
                  <path
                    d={pathD}
                    fill="none"
                    stroke="transparent"
                    strokeWidth={isSelected ? 18 : 12}
                  />

                  {/* Visible luminous curve */}
                  <path
                    d={pathD}
                    fill="none"
                    stroke={strokeColor}
                    strokeWidth={strokeWidth}
                    strokeDasharray={temporal ? '6 4' : undefined}
                    opacity={opacity}
                    filter={
                      isSelected && !goesDark
                        ? temporal
                          ? 'url(#glow-shift)'
                          : 'url(#glow-clash)'
                        : undefined
                    }
                    className="ribbon-arc"
                  />

                  {/* Anchor dots */}
                  <circle
                    cx={x1}
                    cy={TRACK_Y}
                    r={isSelected && !goesDark ? 4.8 : denseMode ? 2.2 : 3}
                    fill={strokeColor}
                    opacity={goesDark ? 0.14 : isSelected ? 1 : 0.6}
                    className="ribbon-arc"
                  />
                  <circle
                    cx={x2}
                    cy={TRACK_Y}
                    r={isSelected && !goesDark ? 4.8 : denseMode ? 2.2 : 3}
                    fill={strokeColor}
                    opacity={goesDark ? 0.14 : isSelected ? 1 : 0.6}
                    className="ribbon-arc"
                  />
                </g>
              );
            })}

            {/* Active Arc Peak Distance Pill (decorative, outside interactive button) */}
            {activeContradiction &&
              (() => {
                const idx = orderedArcs.findIndex(
                  (c) => c.id === activeContradiction.id,
                );
                if (idx < 0) return null;
                const x1 = tokenToX(activeContradiction.claim_a.token_offset);
                const x2 = tokenToX(activeContradiction.claim_b.token_offset);
                const midX = Math.max(
                  TRACK_LEFT + 58,
                  Math.min(TRACK_RIGHT - 58, (x1 + x2) / 2),
                );
                const span = Math.abs(x2 - x1);
                const arcPeak = Math.min(
                  142,
                  Math.max(36, 30 + span * 0.14 + (idx % 5) * 6),
                );
                const temporal = isTemporalShift(activeContradiction);
                const strokeColor = getRelationStrokeColor(activeContradiction);
                const goesDark = compare128k && activeContradiction.outside_128k;

                return (
                  <g
                    aria-hidden="true"
                    pointerEvents="none"
                    opacity={goesDark ? 0.35 : 1}
                    className="ribbon-arc"
                  >
                    <rect
                      x={midX - 54}
                      y={TRACK_Y - arcPeak * 0.52 - 11}
                      width={108}
                      height={20}
                      rx={10}
                      fill="#070B14"
                      stroke={strokeColor}
                      strokeWidth="1.2"
                    />
                    <text
                      x={midX}
                      y={TRACK_Y - arcPeak * 0.52 + 3}
                      textAnchor="middle"
                      fill={
                        temporal
                          ? '#67E8F9'
                          : isDiscrepancy(activeContradiction)
                            ? '#FCD34D'
                            : '#FCA5A5'
                      }
                      fontSize="10"
                      fontFamily="JetBrains Mono, monospace"
                      fontWeight="600"
                    >
                      {formatTokens(activeContradiction.token_distance)} tok
                    </text>
                  </g>
                );
              })()}

            {/* Base Corpus Ribbon Track */}
            <rect
              x={TRACK_LEFT}
              y={TRACK_Y}
              width={Math.max(0, inquirySplitX - TRACK_LEFT)}
              height={TRACK_HEIGHT}
              rx={3}
              fill="url(#us-track)"
              stroke="rgba(148,163,184,0.22)"
              strokeWidth="1"
            />
            <rect
              x={inquirySplitX}
              y={TRACK_Y}
              width={Math.max(0, TRACK_RIGHT - inquirySplitX)}
              height={TRACK_HEIGHT}
              rx={3}
              fill="url(#uk-track)"
              stroke="rgba(148,163,184,0.22)"
              strokeWidth="1"
            />

            {/* Witness Density Ticks (scales cleanly to 124+ witnesses) */}
            {dataset.witnesses.map((w) => {
              const wx = tokenToX(w.token_start);
              return (
                <line
                  key={w.id}
                  x1={wx}
                  y1={TRACK_Y + 3}
                  x2={wx}
                  y2={TRACK_Y + TRACK_HEIGHT - 3}
                  stroke={
                    w.inquiry === 'US'
                      ? 'rgba(129, 140, 248, 0.32)'
                      : 'rgba(251, 191, 36, 0.28)'
                  }
                  strokeWidth="1.2"
                >
                  <title>
                    {w.name} ({w.role}) · {w.inquiry} pp.{w.page_start}–{w.page_end}
                  </title>
                </line>
              );
            })}

            {/* Highlighted Active Witness Anchors & Collision-Free Labels */}
            {activeContradiction &&
              (() => {
                const ax = tokenToX(activeContradiction.claim_a.token_offset);
                const bx = tokenToX(activeContradiction.claim_b.token_offset);
                const color = getRelationStrokeColor(activeContradiction);
                const nameA =
                  activeContradiction.claim_a.witness_name.split(' ').slice(-1)[0] ??
                  activeContradiction.claim_a.witness_name;
                const nameB =
                  activeContradiction.claim_b.witness_name.split(' ').slice(-1)[0] ??
                  activeContradiction.claim_b.witness_name;
                const tooClose = Math.abs(ax - bx) < 74;

                return (
                  <g aria-hidden="true">
                    <rect
                      x={ax - 4}
                      y={TRACK_Y + 1}
                      width={8}
                      height={TRACK_HEIGHT - 2}
                      rx={2}
                      fill={color}
                      stroke="#F8FAFC"
                      strokeWidth="1"
                    />
                    <rect
                      x={bx - 4}
                      y={TRACK_Y + 1}
                      width={8}
                      height={TRACK_HEIGHT - 2}
                      rx={2}
                      fill={color}
                      stroke="#F8FAFC"
                      strokeWidth="1"
                    />
                    <text
                      x={tooClose ? Math.min(ax, bx) - 10 : ax}
                      y={TRACK_Y + TRACK_HEIGHT + 15}
                      textAnchor={tooClose ? 'end' : 'middle'}
                      fill="#F8FAFC"
                      fontSize="10"
                      fontFamily="JetBrains Mono, monospace"
                      fontWeight="600"
                    >
                      {nameA} ({activeContradiction.claim_a.inquiry})
                    </text>
                    <text
                      x={tooClose ? Math.max(ax, bx) + 10 : bx}
                      y={TRACK_Y + TRACK_HEIGHT + 15}
                      textAnchor={tooClose ? 'start' : 'middle'}
                      fill="#F8FAFC"
                      fontSize="10"
                      fontFamily="JetBrains Mono, monospace"
                      fontWeight="600"
                    >
                      {nameB} ({activeContradiction.claim_b.inquiry})
                    </text>
                  </g>
                );
              })()}

            {/* Token Scale Footer */}
            <text
              x={TRACK_LEFT}
              y={SVG_HEIGHT - 4}
              fill="#94A3B8"
              fontSize="9.5"
              fontFamily="JetBrains Mono, monospace"
            >
              0 tokens
            </text>
            <text
              x={TRACK_LEFT + TRACK_WIDTH * 0.5}
              y={SVG_HEIGHT - 4}
              textAnchor="middle"
              fill="#94A3B8"
              fontSize="9.5"
              fontFamily="JetBrains Mono, monospace"
            >
              {formatTokens(Math.round(totalTokens * 0.5))} tokens
            </text>
            <text
              x={TRACK_RIGHT}
              y={SVG_HEIGHT - 4}
              textAnchor="end"
              fill="#94A3B8"
              fontSize="9.5"
              fontFamily="JetBrains Mono, monospace"
            >
              {formatTokens(totalTokens)} tokens
            </text>
          </svg>
        </div>
      </section>

      {/* Split-View Forensic Evidence Inspector (immediately above the fold!) */}
      {activeContradiction && (
        <ContradictionInspector
          contradiction={activeContradiction}
          reportOpen={reportOpen}
          onToggleReport={onToggleReport}
          compare128k={compare128k}
        />
      )}

      {/* Searchable 54-Finding Evidence Directory */}
      <section
        aria-label="All Verified Sworn Findings Directory"
        className="rounded-xl border border-slate-400/15 bg-[#0B1120] p-4"
      >
        <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-slate-200">
              Verified Sworn Findings ({filteredContradictions.length} /{' '}
              {dataset.contradictions.length})
            </h3>
            <span className="hidden font-mono text-[11px] text-slate-400 sm:inline">
              · Use ← / → keys to step through
            </span>
          </div>

          <div className="relative w-full sm:w-72">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search witnesses, topics, or quotes"
              placeholder="Search witness, topic, or quote..."
              className="w-full rounded-lg border border-slate-400/20 bg-[#070B14] py-1.5 pl-8 pr-3 font-mono text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/50 focus:outline-none"
            />
          </div>
        </div>

        <div className="grid max-h-[340px] grid-cols-1 gap-2 overflow-y-auto pr-1 sm:grid-cols-2 lg:grid-cols-3">
          {filteredContradictions.map((c) => {
            const selected = activeContradiction?.id === c.id;
            const temporal = isTemporalShift(c);
            const discrepancy = isDiscrepancy(c);
            const goesDark = compare128k && c.outside_128k;

            return (
              <button
                key={c.id}
                type="button"
                data-testid={`clash-row-${c.id}`}
                onClick={() => onSelectContradiction(c.id)}
                className={`flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left transition-all ${
                  selected
                    ? temporal
                      ? 'border-cyan-400/55 bg-cyan-400/12'
                      : discrepancy
                        ? 'border-amber-400/55 bg-amber-500/12'
                        : 'border-[#FF4D4D]/55 bg-[#FF4D4D]/12'
                    : goesDark
                      ? 'border-slate-700/40 bg-[#070B14]/60 hover:border-slate-500/50 hover:bg-[#10192D]'
                      : 'border-slate-400/15 bg-[#070B14]/85 hover:border-slate-400/35 hover:bg-[#10192D]'
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                        temporal
                          ? 'bg-[#22D3EE]'
                          : discrepancy
                            ? 'bg-[#F59E0B]'
                            : 'bg-[#FF4D4D]'
                      }`}
                    />
                    <span className="truncate text-xs font-medium text-slate-100">
                      {c.headline}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate font-mono text-[10px] text-slate-400">
                    {c.claim_a.witness_name} ({c.claim_a.page}) ↔{' '}
                    {c.claim_b.witness_name} ({c.claim_b.page})
                  </div>
                </div>
                <span
                  className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                    c.outside_128k
                      ? 'bg-[#FF4D4D]/15 text-[#FF8C8C]'
                      : 'bg-emerald-500/15 text-emerald-300'
                  }`}
                >
                  {formatTokens(c.token_distance)}
                </span>
              </button>
            );
          })}
        </div>
      </section>
    </div>
  );
}

interface FilterPillProps {
  testId: string;
  active: boolean;
  onClick: () => void;
  label: string;
}

function FilterPill({ testId, active, onClick, label }: FilterPillProps) {
  return (
    <button
      type="button"
      data-testid={testId}
      onClick={onClick}
      className={`cursor-pointer rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
        active
          ? 'border-cyan-400/45 bg-cyan-400/12 text-cyan-200'
          : 'border-slate-400/15 bg-[#070B14] text-slate-400 hover:border-slate-400/30 hover:text-slate-200'
      }`}
    >
      {label}
    </button>
  );
}
