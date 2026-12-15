import {
  AlertCircle,
  BookOpenCheck,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  FileSearch,
  Scale,
  ShieldCheck,
} from 'lucide-react';
import {
  formatExactTokens,
  isDiscrepancy,
  isTemporalShift,
  WINDOW_128K,
} from '../lib/normalizeFindings';
import type { Contradiction, TestimonyClaim } from '../types/findings';

interface ContradictionInspectorProps {
  contradiction: Contradiction;
  reportOpen: boolean;
  onToggleReport: () => void;
  compare128k: boolean;
}

export function ContradictionInspector({
  contradiction,
  reportOpen,
  onToggleReport,
  compare128k,
}: ContradictionInspectorProps) {
  const temporal = isTemporalShift(contradiction);
  const discrepancy = isDiscrepancy(contradiction);
  const multiplier = (contradiction.token_distance / WINDOW_128K).toFixed(1);
  const eclipsedBy128k = compare128k && contradiction.outside_128k;

  return (
    <section
      data-testid="inspector-panel"
      aria-label="Cross-Examination Evidence Split View"
      className="animate-panel-enter rounded-xl border border-slate-400/15 bg-[#0B1120] p-4 sm:p-5"
    >
      {/* Top metadata bar */}
      <div className="flex flex-col gap-3 border-b border-slate-400/10 pb-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded border border-slate-400/20 bg-slate-900 px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider text-slate-300">
              {contradiction.topic}
            </span>

            {contradiction.verified_verbatim && (
              <span className="inline-flex items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[11px] font-medium text-emerald-300">
                <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                Verified Verbatim
              </span>
            )}

            <span
              data-testid="snap-verdict-badge"
              className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${
                temporal
                  ? 'border-cyan-400/35 bg-cyan-400/10 text-cyan-200'
                  : discrepancy
                    ? 'border-amber-400/40 bg-amber-500/12 text-amber-200'
                    : 'border-[#FF4D4D]/40 bg-[#FF4D4D]/12 text-[#FF8585]'
              }`}
            >
              {temporal ? (
                <>
                  <Clock className="h-3 w-3" aria-hidden="true" />
                  Different Moments — Not a Contradiction
                </>
              ) : discrepancy ? (
                <>
                  <AlertCircle className="h-3 w-3" aria-hidden="true" />
                  Sworn Discrepancy
                </>
              ) : (
                <>
                  <Scale className="h-3 w-3" aria-hidden="true" />
                  Direct Contradiction
                </>
              )}
            </span>
          </div>

          <h2 className="text-lg font-semibold tracking-tight text-slate-50 sm:text-xl">
            {contradiction.headline}
          </h2>
        </div>

        {/* Exact Token Distance + Snap 1.3 score */}
        <div className="flex flex-wrap items-center gap-2 lg:flex-col lg:items-end">
          <div
            data-testid="token-distance-badge"
            className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 font-mono text-xs ${
              contradiction.outside_128k
                ? 'border-[#FF4D4D]/35 bg-[#FF4D4D]/10 text-[#FF8C8C]'
                : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
            }`}
          >
            <span className="font-semibold">
              {formatExactTokens(contradiction.token_distance)} tokens apart
            </span>
            <span className="text-slate-500" aria-hidden="true">
              |
            </span>
            <span className="text-[11px]">
              {contradiction.outside_128k
                ? `${multiplier}× beyond 128k`
                : 'Within 128k window'}
            </span>
          </div>

          {contradiction.snap_triage && (
            <div className="font-mono text-[11px] text-slate-400">
              SubQ Snap 1.3 · Same event{' '}
              <span className="text-slate-200">
                {Math.round(contradiction.snap_triage.same_event * 100)}%
              </span>{' '}
              · Temporal shift{' '}
              <span className="text-slate-200">
                {Math.round(contradiction.snap_triage.temporal_shift * 100)}%
              </span>
            </div>
          )}
        </div>
      </div>

      {eclipsedBy128k && (
        <div className="mt-3 rounded-lg border border-amber-400/25 bg-amber-500/10 px-3 py-2 font-mono text-xs text-amber-200">
          128k Window Simulation Active: these two sworn passages sit{' '}
          <strong className="text-amber-100">
            {formatExactTokens(contradiction.token_distance)} tokens
          </strong>{' '}
          apart and cannot fit simultaneously inside any single 128k context pass.
        </div>
      )}

      {/* Side-by-side Sworn Quotes */}
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <QuoteCard
          label="Sworn Account A"
          claim={contradiction.claim_a}
          accent={temporal ? 'cyan' : 'amber'}
          testId="quote-a"
          scanLinkTestId="scan-link-a"
        />
        <QuoteCard
          label="Sworn Account B"
          claim={contradiction.claim_b}
          accent={temporal ? 'cyan' : 'clash'}
          testId="quote-b"
          scanLinkTestId="scan-link-b"
        />
      </div>

      {/* Corroborating witnesses strip (e.g., 8 Senate break-up witnesses) */}
      {contradiction.corroborating_witnesses &&
        contradiction.corroborating_witnesses.length > 0 && (
          <div className="mt-4 rounded-lg border border-slate-400/12 bg-[#070B14]/70 p-3">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] font-medium uppercase tracking-wider text-slate-400">
                Corroborating Sworn Witnesses ({contradiction.corroborating_witnesses.length})
              </span>
              <span className="font-mono text-[11px] text-slate-400">
                US Senate Inquiry Record
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {contradiction.corroborating_witnesses.map((entry) => (
                <span
                  key={entry}
                  className="rounded border border-slate-400/15 bg-[#10192D] px-2 py-0.5 font-mono text-[11px] text-slate-200"
                >
                  {entry}
                </span>
              ))}
            </div>
          </div>
        )}

      {/* Official 1912 Report Collapsible Card */}
      {contradiction.official_report && (
        <div className="mt-4 border-t border-slate-400/10 pt-4">
          <button
            type="button"
            data-testid="reveal-report"
            aria-expanded={reportOpen}
            onClick={onToggleReport}
            className="inline-flex w-full cursor-pointer items-center justify-between rounded-lg border border-emerald-500/30 bg-emerald-500/8 px-3.5 py-2.5 text-left text-xs font-medium text-emerald-200 transition-colors hover:border-emerald-400/50 hover:bg-emerald-500/14"
          >
            <span className="inline-flex items-center gap-2 font-mono uppercase tracking-wider">
              <BookOpenCheck className="h-4 w-4 text-emerald-400" aria-hidden="true" />
              {reportOpen ? 'Hide Official 1912 Report' : 'Reveal Official 1912 Report'}
            </span>
            {reportOpen ? (
              <ChevronUp className="h-4 w-4 text-emerald-300" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 text-emerald-300" aria-hidden="true" />
            )}
          </button>

          {reportOpen && (
            <div
              data-testid="official-report-card"
              className="animate-panel-enter mt-2.5 rounded-lg border border-emerald-500/25 bg-[#070B14] p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-emerald-400">
                  Official 1912 Finding · {contradiction.official_report.page}
                </span>
                {contradiction.official_report.url && (
                  <a
                    href={contradiction.official_report.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 font-mono text-[11px] text-cyan-300 hover:text-cyan-200 hover:underline"
                  >
                    Read Official Report
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                )}
              </div>

              <blockquote className="mt-2 border-l-2 border-emerald-400/60 pl-3 font-serif text-base italic text-slate-100">
                “{contradiction.official_report.quote}”
              </blockquote>

              {contradiction.official_report.post_hoc_note && (
                <p className="mt-2.5 rounded-md border border-slate-400/15 bg-[#10192D]/80 px-3 py-2 text-xs leading-relaxed text-slate-300">
                  <span className="mr-1.5 font-mono text-[11px] font-semibold uppercase text-emerald-300">
                    Historical Record:
                  </span>
                  {contradiction.official_report.post_hoc_note}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

interface QuoteCardProps {
  label: string;
  claim: TestimonyClaim;
  accent: 'amber' | 'clash' | 'cyan';
  testId: string;
  scanLinkTestId: string;
}

function QuoteCard({ label, claim, accent, testId, scanLinkTestId }: QuoteCardProps) {
  const borderClass =
    accent === 'clash'
      ? 'border-[#FF4D4D]/30'
      : accent === 'cyan'
        ? 'border-cyan-400/25'
        : 'border-amber-400/25';

  const badgeClass =
    claim.inquiry === 'US'
      ? 'border-indigo-400/30 bg-indigo-500/10 text-indigo-200'
      : 'border-amber-400/30 bg-amber-500/10 text-amber-200';

  return (
    <article
      data-testid={testId}
      className={`flex flex-col justify-between rounded-xl border ${borderClass} bg-[#10192D]/75 p-4`}
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
            {label}
          </span>
          <div className="flex items-center gap-1.5">
            <span
              className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${badgeClass}`}
            >
              {claim.inquiry === 'US' ? 'US SENATE 1912' : 'BRITISH INQUIRY 1912'}
            </span>
            <span className="rounded border border-slate-400/20 bg-[#070B14] px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
              {claim.page}
            </span>
          </div>
        </div>

        <div className="mt-2.5">
          <h3 className="text-sm font-semibold text-slate-50">{claim.witness_name}</h3>
          {claim.witness_role && (
            <p className="text-xs text-slate-400">{claim.witness_role}</p>
          )}
        </div>

        <blockquote className="mt-3 rounded-lg border border-slate-400/10 bg-[#070B14]/80 p-3 font-serif text-[16px] leading-relaxed text-slate-100">
          “{claim.quote}”
        </blockquote>
      </div>

      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-400/10 pt-2.5 font-mono text-[11px]">
        <span className="text-slate-400">
          Offset:{' '}
          <span className="text-slate-200">
            {formatExactTokens(claim.token_offset)} tok
          </span>
        </span>

        <div className="flex flex-wrap items-center gap-3">
          {claim.scan_url && (
            <a
              href={claim.scan_url}
              target="_blank"
              rel="noreferrer"
              data-testid={scanLinkTestId}
              className="inline-flex items-center gap-1 text-cyan-300 transition-colors hover:text-cyan-200 hover:underline"
            >
              <FileSearch className="h-3 w-3" aria-hidden="true" />
              1912 Scan (Archive.org)
              <ExternalLink className="h-3 w-3" aria-hidden="true" />
            </a>
          )}
          {claim.source_url && (
            <a
              href={claim.source_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-slate-400 transition-colors hover:text-slate-200 hover:underline"
            >
              Inquiry Index
              <ExternalLink className="h-3 w-3" aria-hidden="true" />
            </a>
          )}
        </div>
      </div>
    </article>
  );
}
