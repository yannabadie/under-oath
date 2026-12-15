import {
  Anchor,
  ArrowRight,
  Clock,
  FileText,
  Scale,
  ShieldCheck,
  Waves,
} from 'lucide-react';
import { useMemo } from 'react';
import type { LifeboatData, LifeboatPhase } from '../types/findings';

interface LifeboatsViewProps {
  lifeboats: LifeboatData[];
  selectedBoatId: string;
  onSelectBoat: (boatId: string) => void;
  phaseIndex: number;
  onChangePhase: (index: number) => void;
  onJumpToContradiction: (contradictionId: string) => void;
}

const PHASES: { id: LifeboatPhase; label: string; time: string; caption: string }[] = [
  {
    id: 'launch',
    label: 'Launch',
    time: '00:40 – 02:05',
    caption: 'Initial headcounts lowered from Titanic boat deck davits (Boat 14: 40–50 · Boat 12: ~40)',
  },
  {
    id: 'transfer',
    label: 'Mid-Sea Transfer',
    time: '02:30 – 03:30',
    caption: 'Fifth Officer Lowe transfers Boat 14 passengers into Boat 12 (~60) to return for swimmers',
  },
  {
    id: 'rescue',
    label: 'Carpathia Rescue',
    time: '04:10 – 08:30',
    caption: 'Boat 12 reaches Carpathia carrying ~70 after Collapsible B transfer · Different moments, not a contradiction',
  },
];

const MAP_W = 1000;
const MAP_H = 380;

export function LifeboatsView({
  lifeboats,
  selectedBoatId,
  onSelectBoat,
  phaseIndex,
  onChangePhase,
  onJumpToContradiction,
}: LifeboatsViewProps) {
  const activePhase = PHASES[phaseIndex] ?? PHASES[0];

  const selectedBoat = useMemo(
    () => lifeboats.find((b) => b.id === selectedBoatId) ?? lifeboats[0],
    [lifeboats, selectedBoatId],
  );

  const boatById = useMemo(
    () => new Map(lifeboats.map((b) => [b.id, b])),
    [lifeboats],
  );

  const boat14 = boatById.get('14');
  const boat12 = boatById.get('12');
  const showTransferFlow =
    phaseIndex >= 1 || selectedBoat?.id === '14' || selectedBoat?.id === '12';

  const getBoatCoords = (boat: LifeboatData) => ({
    x: (boat.x_pct / 100) * MAP_W,
    y: (boat.y_pct / 100) * MAP_H,
  });

  const boat14Coords = boat14 ? getBoatCoords(boat14) : { x: 730, y: 304 };
  const boat12Coords = boat12 ? getBoatCoords(boat12) : { x: 680, y: 304 };

  const dynamicBadge1412 =
    phaseIndex === 0
      ? 'Launch: 40–50 aboard'
      : phaseIndex === 1
        ? 'Transfer 14 → 12: ~60'
        : 'Rescue: ~70 aboard Boat 12';

  return (
    <div className="space-y-4">
      {/* Interactive Temporal Timeline Bar */}
      <section
        aria-label="Evacuation Temporal Phase Timeline"
        className="rounded-xl border border-slate-400/15 bg-[#0B1120] p-4"
      >
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <Clock className="h-4 w-4 text-cyan-400" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-slate-50">
                20 Lifeboats Deck Map &amp; Mid-Sea Transfer Timeline
              </h2>
            </div>
            <p className="mt-1 text-xs text-slate-400">{activePhase.caption}</p>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {PHASES.map((phase, idx) => {
              const active = idx === phaseIndex;
              return (
                <button
                  key={phase.id}
                  type="button"
                  data-testid={`phase-${phase.id}`}
                  onClick={() => onChangePhase(idx)}
                  className={`cursor-pointer rounded-md border px-2.5 py-1.5 font-mono text-[11px] font-medium transition-all ${
                    active
                      ? 'border-cyan-400/50 bg-cyan-400/15 text-cyan-200 shadow-[0_0_16px_rgba(34,211,238,0.14)]'
                      : 'border-slate-400/15 bg-[#070B14] text-slate-400 hover:border-slate-400/35 hover:text-slate-200'
                  }`}
                >
                  {idx + 1}. {phase.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Accessible Range Slider for Playwright & Keyboard scrub */}
        <div className="mt-3 flex items-center gap-3">
          <span className="font-mono text-[11px] text-slate-400">Launch</span>
          <input
            type="range"
            min={0}
            max={2}
            step={1}
            value={phaseIndex}
            data-testid="timeline-slider"
            aria-label="Evacuation timeline phase"
            onChange={(e) => onChangePhase(Number(e.target.value))}
            className="h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-800 accent-cyan-400"
          />
          <span className="font-mono text-[11px] text-slate-400">Rescue</span>
        </div>
      </section>

      {/* Main Split: SVG Zenithal Hull Blueprint + Boat Forensic Dossier */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Blueprint Canvas */}
        <section
          aria-label="RMS Titanic Boat Deck Schematic"
          className="bg-forensic-grid relative overflow-hidden rounded-xl border border-slate-400/15 bg-[#0B1120] p-3 sm:p-4 xl:col-span-8"
        >
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] text-slate-400">
            <span className="inline-flex items-center gap-1.5 text-slate-200">
              <Anchor className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              RMS TITANIC · BOAT DECK (ZENITHAL VIEW)
            </span>
            <div className="flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#FF4D4D]" />
                Direct Clash (39 vs 71)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#22D3EE]" />
                Mid-Sea Transfer (14 → 12)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-slate-500" />
                Consistent Record
              </span>
            </div>
          </div>

          <div className="w-full overflow-x-auto pb-1">
            <svg
              viewBox={`0 0 ${MAP_W} ${MAP_H}`}
              className="h-auto min-w-[640px] w-full select-none"
              role="group"
              aria-label="Top-down schematic of RMS Titanic boat deck showing all 20 lifeboats"
            >
              <defs>
                <filter id="boat-glow-red" x="-40%" y="-40%" width="180%" height="180%">
                  <feGaussianBlur stdDeviation="4" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
                <filter id="boat-glow-cyan" x="-40%" y="-40%" width="180%" height="180%">
                  <feGaussianBlur stdDeviation="3.5" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
                <linearGradient id="hull-fill" x1="0" y1="0" x2="1" y2="0">
                  <stop offset="0%" stopColor="#0F172A" />
                  <stop offset="50%" stopColor="#13203A" />
                  <stop offset="100%" stopColor="#0E172A" />
                </linearGradient>
              </defs>

              {/* Starboard / Port Labels */}
              <text
                x={MAP_W / 2}
                y={22}
                textAnchor="middle"
                fill="#64748B"
                fontSize="10.5"
                fontFamily="JetBrains Mono, monospace"
                letterSpacing="0.16em"
              >
                STARBOARD (ODD BOATS 1–15 · A, C)
              </text>
              <text
                x={MAP_W / 2}
                y={MAP_H - 6}
                textAnchor="middle"
                fill="#94A3B8"
                fontSize="10"
                fontFamily="JetBrains Mono, monospace"
                letterSpacing="0.16em"
              >
                PORT (EVEN BOATS 2–16 · B, D)
              </text>

              {/* Bow & Stern directional markers */}
              <text
                x={36}
                y={MAP_H / 2 + 4}
                fill="#475569"
                fontSize="10"
                fontFamily="JetBrains Mono, monospace"
                fontWeight="600"
              >
                BOW ◀
              </text>
              <text
                x={MAP_W - 36}
                y={MAP_H / 2 + 4}
                textAnchor="end"
                fill="#475569"
                fontSize="10"
                fontFamily="JetBrains Mono, monospace"
                fontWeight="600"
              >
                ▶ STERN
              </text>

              {/* Main Ship Hull Silhouette (original zenithal architectural vector) */}
              <path
                d="M 86 190
                   C 122 142, 185 114, 275 112
                   L 770 112
                   C 842 114, 892 140, 916 190
                   C 892 240, 842 266, 770 268
                   L 275 268
                   C 185 266, 122 238, 86 190 Z"
                fill="url(#hull-fill)"
                stroke="rgba(148,163,184,0.34)"
                strokeWidth="1.5"
              />

              {/* Inner Boat Deck Superstructure */}
              <path
                d="M 190 132
                   L 790 132
                   C 824 134, 848 156, 854 190
                   C 848 224, 824 246, 790 248
                   L 190 248
                   C 172 230, 172 150, 190 132 Z"
                fill="#0B1325"
                stroke="rgba(148,163,184,0.18)"
                strokeWidth="1"
              />

              {/* Centerline & Bridge */}
              <line
                x1={105}
                y1={190}
                x2={895}
                y2={190}
                stroke="rgba(148,163,184,0.1)"
                strokeDasharray="6 6"
                strokeWidth="1"
              />
              <rect
                x={206}
                y={152}
                width={26}
                height={76}
                rx={4}
                fill="#1E293B"
                stroke="rgba(148,163,184,0.3)"
                strokeWidth="1"
              />
              <text
                x={219}
                y={193}
                textAnchor="middle"
                fill="#94A3B8"
                fontSize="8"
                fontFamily="JetBrains Mono, monospace"
                transform="rotate(-90 219 193)"
              >
                BRIDGE
              </text>

              {/* Four Iconic Funnels along Centerline */}
              {[330, 445, 560, 675].map((fx, i) => (
                <g key={fx}>
                  <ellipse
                    cx={fx}
                    cy={190}
                    rx={26}
                    ry={15}
                    fill="#182338"
                    stroke="rgba(245,158,11,0.35)"
                    strokeWidth="1.2"
                  />
                  <ellipse
                    cx={fx}
                    cy={190}
                    rx={17}
                    ry={9}
                    fill="#070B14"
                    stroke="rgba(148,163,184,0.22)"
                    strokeWidth="0.8"
                  />
                  <text
                    x={fx}
                    y={193}
                    textAnchor="middle"
                    fill="#64748B"
                    fontSize="8.5"
                    fontFamily="JetBrains Mono, monospace"
                  >
                    F{i + 1}
                  </text>
                </g>
              ))}

              {/* Animated Boat 14 -> Boat 12 Mid-Sea Transfer Arc */}
              {showTransferFlow && (
                <g data-testid="transfer-flow-14-12">
                  <path
                    d={`M ${boat14Coords.x} ${boat14Coords.y + 14} Q ${(boat14Coords.x + boat12Coords.x) / 2} ${boat14Coords.y + 56} ${boat12Coords.x} ${boat12Coords.y + 14}`}
                    fill="none"
                    stroke="#22D3EE"
                    strokeWidth="2.8"
                    strokeDasharray="7 5"
                    filter="url(#boat-glow-cyan)"
                    className="animate-flow-dash"
                  />
                  {/* Arrowhead at Boat 12 */}
                  <polygon
                    points={`${boat12Coords.x},${boat12Coords.y + 13} ${boat12Coords.x + 8},${boat12Coords.y + 22} ${boat12Coords.x - 2},${boat12Coords.y + 23}`}
                    fill="#22D3EE"
                  />
                  {/* Transfer Callout Pill */}
                  <rect
                    x={boat12Coords.x - 56}
                    y={boat14Coords.y + 30}
                    width={176}
                    height={20}
                    rx={10}
                    fill="#070B14"
                    stroke="#22D3EE"
                    strokeWidth="1"
                  />
                  <text
                    x={boat12Coords.x + 32}
                    y={boat14Coords.y + 43}
                    textAnchor="middle"
                    fill="#67E8F9"
                    fontSize="9.5"
                    fontFamily="JetBrains Mono, monospace"
                    fontWeight="600"
                  >
                    {dynamicBadge1412}
                  </text>
                </g>
              )}

              {/* All 20 Lifeboats */}
              {lifeboats.map((boat) => {
                const { x, y } = getBoatCoords(boat);
                const isSelected = selectedBoat?.id === boat.id;
                const isClash = boat.status === 'direct_contradiction';
                const isTransfer = boat.status === 'temporal_shift';

                const fill = isClash
                  ? '#FF4D4D'
                  : isTransfer
                    ? '#22D3EE'
                    : isSelected
                      ? '#10B981'
                      : '#1E293B';

                const stroke = isSelected
                  ? '#F8FAFC'
                  : isClash
                    ? '#FCA5A5'
                    : isTransfer
                      ? '#67E8F9'
                      : 'rgba(148,163,184,0.45)';

                const textColor =
                  isClash || isTransfer || isSelected ? '#070B14' : '#CBD5E1';

                return (
                  <g
                    key={boat.id}
                    data-testid={`boat-${boat.id}`}
                    role="button"
                    tabIndex={0}
                    aria-label={`${boat.label} (${boat.side} side, official report: ${boat.official_report_count})`}
                    aria-pressed={isSelected}
                    onClick={() => onSelectBoat(boat.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onSelectBoat(boat.id);
                      }
                    }}
                    className="cursor-pointer focus:outline-none"
                  >
                    {/* Pulsing beacon ring on direct contradiction boats */}
                    {isClash && (
                      <circle
                        cx={x}
                        cy={y}
                        r={22}
                        fill="rgba(255,77,77,0.2)"
                        stroke="#FF4D4D"
                        strokeWidth="1.5"
                        className="animate-beacon"
                      />
                    )}

                    {/* Subtle cyan ring on Boat 14 & 12 when active in timeline */}
                    {isTransfer && showTransferFlow && (
                      <circle
                        cx={x}
                        cy={y}
                        r={19}
                        fill="rgba(34,211,238,0.14)"
                        stroke="#22D3EE"
                        strokeWidth="1.2"
                      />
                    )}

                    {/* Boat capsule shape */}
                    <rect
                      x={x - 18}
                      y={y - 10}
                      width={36}
                      height={20}
                      rx={10}
                      fill={fill}
                      stroke={stroke}
                      strokeWidth={isSelected ? 2 : 1.2}
                      filter={
                        isClash
                          ? 'url(#boat-glow-red)'
                          : isTransfer
                            ? 'url(#boat-glow-cyan)'
                            : undefined
                      }
                    />
                    <text
                      x={x}
                      y={y + 3.5}
                      textAnchor="middle"
                      fill={textColor}
                      fontSize="10"
                      fontFamily="JetBrains Mono, monospace"
                      fontWeight="700"
                    >
                      {boat.id}
                    </text>
                  </g>
                );
              })}

              {/* Decorative 39 vs 71 callout pill above Collapsible C (outside interactive button) */}
              {(() => {
                const boatC = boatById.get('C');
                if (!boatC) return null;
                const { x, y } = getBoatCoords(boatC);
                return (
                  <g aria-hidden="true" pointerEvents="none">
                    <rect
                      x={x - 35}
                      y={y - 38}
                      width={70}
                      height={18}
                      rx={9}
                      fill="#070B14"
                      stroke="#FF4D4D"
                      strokeWidth="1"
                    />
                    <text
                      x={x}
                      y={y - 26}
                      textAnchor="middle"
                      fill="#FF9494"
                      fontSize="9.5"
                      fontFamily="JetBrains Mono, monospace"
                      fontWeight="700"
                    >
                      39 vs 71
                    </text>
                  </g>
                );
              })()}
            </svg>
          </div>

          {/* Mobile-friendly 20-Boat Quick Selector Pills */}
          <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-400/10 pt-3">
            {lifeboats.map((boat) => {
              const active = selectedBoat?.id === boat.id;
              const isClash = boat.status === 'direct_contradiction';
              const isTransfer = boat.status === 'temporal_shift';
              return (
                <button
                  key={boat.id}
                  type="button"
                  onClick={() => onSelectBoat(boat.id)}
                  className={`cursor-pointer rounded border px-2 py-0.5 font-mono text-[11px] font-medium transition-colors ${
                    active
                      ? 'border-slate-200 bg-slate-100 text-[#070B14]'
                      : isClash
                        ? 'border-[#FF4D4D]/50 bg-[#FF4D4D]/15 text-[#FF9494] hover:bg-[#FF4D4D]/25'
                        : isTransfer
                          ? 'border-cyan-400/45 bg-cyan-400/12 text-cyan-200 hover:bg-cyan-400/20'
                          : 'border-slate-400/15 bg-[#070B14] text-slate-400 hover:border-slate-400/35 hover:text-slate-200'
                  }`}
                >
                  {boat.id}
                </button>
              );
            })}
          </div>
        </section>

        {/* Selected Boat Forensic Detail Card */}
        {selectedBoat && (
          <aside
            data-testid="lifeboat-detail-card"
            aria-label="Selected Lifeboat Sworn Records"
            className="animate-panel-enter flex flex-col justify-between rounded-xl border border-slate-400/15 bg-[#0B1120] p-4 sm:p-5 xl:col-span-4"
          >
            <div className="space-y-4">
              {/* Boat Header */}
              <div className="border-b border-slate-400/10 pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                    {selectedBoat.side} side
                    {selectedBoat.launched_time ? ` · ${selectedBoat.launched_time}` : ''}
                  </span>
                  {selectedBoat.status === 'direct_contradiction' ? (
                    <span className="inline-flex items-center gap-1 rounded border border-[#FF4D4D]/40 bg-[#FF4D4D]/12 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#FF8C8C]">
                      <Scale className="h-3 w-3" aria-hidden="true" />
                      Direct Contradiction
                    </span>
                  ) : selectedBoat.status === 'temporal_shift' ? (
                    <span className="inline-flex items-center gap-1 rounded border border-cyan-400/40 bg-cyan-400/12 px-2 py-0.5 font-mono text-[10px] font-semibold text-cyan-200">
                      <Waves className="h-3 w-3" aria-hidden="true" />
                      Different Moments
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
                      <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                      Consistent Record
                    </span>
                  )}
                </div>

                <h3 className="mt-1.5 text-lg font-semibold text-slate-50">
                  {selectedBoat.label}
                </h3>
                {selectedBoat.capacity && (
                  <p className="font-mono text-xs text-slate-400">
                    Rated capacity: {selectedBoat.capacity} persons
                  </p>
                )}
              </div>

              {/* Official British Report Line */}
              <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/8 p-3">
                <div className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  Official 1912 British Report (p. 51)
                </div>
                <div className="mt-1 font-mono text-base font-bold text-slate-50">
                  {selectedBoat.official_report_count}
                </div>
              </div>

              {/* Sworn Witness Counts */}
              <div className="space-y-2">
                <h4 className="font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Sworn Testimony Headcounts ({selectedBoat.reported_counts.length})
                </h4>
                {selectedBoat.reported_counts.map((rep, idx) => {
                  const phaseMatches = rep.phase === activePhase.id;
                  return (
                    <div
                      key={`${rep.witness}-${idx}`}
                      className={`rounded-lg border p-3 transition-colors ${
                        phaseMatches && selectedBoat.status === 'temporal_shift'
                          ? 'border-cyan-400/45 bg-cyan-400/10'
                          : 'border-slate-400/15 bg-[#10192D]/80'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-100">
                          {rep.witness}
                        </span>
                        <span className="rounded border border-slate-400/20 bg-[#070B14] px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                          {rep.page}
                        </span>
                      </div>
                      <div className="mt-1 flex items-center justify-between gap-2">
                        <span className="font-mono text-sm font-bold text-cyan-200">
                          {rep.count_label}
                        </span>
                        <span className="font-mono text-[10px] uppercase text-slate-400">
                          {rep.phase}
                        </span>
                      </div>
                      {rep.quote && (
                        <p className="mt-1.5 font-serif text-xs italic text-slate-300">
                          “{rep.quote}”
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>

              {selectedBoat.summary_note && (
                <p className="text-xs leading-relaxed text-slate-300">
                  {selectedBoat.summary_note}
                </p>
              )}
            </div>

            {selectedBoat.contradiction_ids.length > 0 && (
              <button
                type="button"
                onClick={() => onJumpToContradiction(selectedBoat.contradiction_ids[0])}
                className="mt-4 inline-flex w-full cursor-pointer items-center justify-center gap-2 rounded-lg border border-cyan-400/40 bg-cyan-400/12 px-3 py-2 text-xs font-semibold text-cyan-200 transition-colors hover:bg-cyan-400/20"
              >
                Inspect Verbatim Clash in Ribbon
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            )}
          </aside>
        )}
      </div>
    </div>
  );
}
