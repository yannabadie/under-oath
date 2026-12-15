import { AlertTriangle, ExternalLink, RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { BenchmarkView } from './components/BenchmarkView';
import { ByokModal } from './components/ByokModal';
import { LifeboatsView } from './components/LifeboatsView';
import { RibbonView } from './components/RibbonView';
import { TelemetryHeader } from './components/TelemetryHeader';
import { normalizeFindings } from './lib/normalizeFindings';
import type { ActiveTab, FindingsDataset, TopicFilter } from './types/findings';

function readUrlOptions(): {
  cleanDemo: boolean;
  initialTab: ActiveTab;
  initialSelect: string | null;
} {
  if (typeof window === 'undefined') {
    return { cleanDemo: false, initialTab: 'ribbon', initialSelect: null };
  }
  const params = new URLSearchParams(window.location.search);
  const cleanDemo = params.get('demo') === 'clean';
  const viewParam = params.get('view');
  const initialTab: ActiveTab =
    viewParam === 'lifeboats' || viewParam === 'benchmark' ? viewParam : 'ribbon';
  const initialSelect = params.get('select');
  return { cleanDemo, initialTab, initialSelect };
}

export function App() {
  const [{ cleanDemo, initialTab, initialSelect }] = useState(readUrlOptions);
  const [dataset, setDataset] = useState<FindingsDataset | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<ActiveTab>(initialTab);
  const [selectedContradictionId, setSelectedContradictionId] = useState<string>('');
  const [compare128k, setCompare128k] = useState(false);
  const [topicFilter, setTopicFilter] = useState<TopicFilter>('all');
  const [reportOpen, setReportOpen] = useState(false);

  const [selectedBoatId, setSelectedBoatId] = useState<string>('C');
  const [phaseIndex, setPhaseIndex] = useState<number>(0);
  const [byokOpen, setByokOpen] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const base = import.meta.env.BASE_URL || '/';
      const dataUrl = `${base.endsWith('/') ? base : `${base}/`}data/findings.json`;
      const response = await fetch(dataUrl, { cache: 'no-cache' });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status} while loading findings.json`);
      }
      const raw = (await response.json()) as FindingsDataset;
      const normalized = normalizeFindings(raw);
      setDataset(normalized);

      const defaultId =
        (initialSelect &&
          normalized.contradictions.find((c) => c.id === initialSelect)?.id) ||
        normalized.contradictions.find((c) => c.id === 'breakup-lightoller-bright')?.id ||
        normalized.contradictions[0]?.id ||
        '';
      setSelectedContradictionId(defaultId);

      const hasBoatC = normalized.lifeboats.some((b) => b.id === 'C');
      setSelectedBoatId(hasBoatC ? 'C' : normalized.lifeboats[0]?.id || '');
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to load sworn inquiry findings.',
      );
    } finally {
      setLoading(false);
    }
  }, [initialSelect]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleSelectContradiction = useCallback((id: string) => {
    setSelectedContradictionId(id);
    setReportOpen(false);
  }, []);

  const handleJumpToContradiction = useCallback((contradictionId: string) => {
    setTopicFilter('all');
    setSelectedContradictionId(contradictionId);
    setReportOpen(false);
    setActiveTab('ribbon');
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen bg-[#070B14] px-4 py-12 text-slate-200">
        <div className="mx-auto max-w-[1440px] space-y-4" aria-busy="true" aria-label="Loading Under Oath findings">
          <div className="h-10 w-64 animate-pulse rounded-lg bg-[#0B1120]" />
          <div className="h-64 w-full animate-pulse rounded-xl border border-slate-400/10 bg-[#0B1120]" />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="h-44 animate-pulse rounded-xl border border-slate-400/10 bg-[#0B1120]" />
            <div className="h-44 animate-pulse rounded-xl border border-slate-400/10 bg-[#0B1120]" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !dataset) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#070B14] p-4">
        <div className="w-full max-w-md rounded-xl border border-[#FF4D4D]/35 bg-[#0B1120] p-6 text-center">
          <AlertTriangle className="mx-auto h-8 w-8 text-[#FF4D4D]" aria-hidden="true" />
          <h1 className="mt-3 text-base font-semibold text-slate-100">
            Could not load sworn testimony data
          </h1>
          <p className="mt-1 font-mono text-xs text-slate-400">
            {error || 'findings.json is unavailable.'}
          </p>
          <button
            type="button"
            onClick={() => void loadData()}
            className="mt-4 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-cyan-400/12 px-3.5 py-2 font-mono text-xs font-semibold text-cyan-200 hover:bg-cyan-400/20"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        </div>
      </div>
    );
  }

  const maxTokenDistance = dataset.contradictions.reduce(
    (max, c) => Math.max(max, c.token_distance),
    0,
  );
  const totalFindingsCount = dataset.contradictions.length;
  const totalOutside128kCount = dataset.contradictions.filter(
    (c) => c.outside_128k,
  ).length;

  return (
    <div className="flex min-h-screen flex-col bg-[#070B14] text-slate-100">
      <TelemetryHeader
        meta={dataset.meta}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        onOpenByok={() => setByokOpen(true)}
        cleanDemo={cleanDemo}
        maxTokenDistance={maxTokenDistance}
      />

      <main className="mx-auto w-full max-w-[1440px] flex-1 px-3 py-4 sm:px-6 sm:py-5">
        {activeTab === 'ribbon' && (
          <RibbonView
            dataset={dataset}
            selectedId={selectedContradictionId}
            onSelectContradiction={handleSelectContradiction}
            compare128k={compare128k}
            onToggle128k={() => setCompare128k((prev) => !prev)}
            topicFilter={topicFilter}
            onChangeTopicFilter={setTopicFilter}
            reportOpen={reportOpen}
            onToggleReport={() => setReportOpen((prev) => !prev)}
          />
        )}

        {activeTab === 'lifeboats' && (
          <LifeboatsView
            lifeboats={dataset.lifeboats}
            selectedBoatId={selectedBoatId}
            onSelectBoat={setSelectedBoatId}
            phaseIndex={phaseIndex}
            onChangePhase={setPhaseIndex}
            onJumpToContradiction={handleJumpToContradiction}
          />
        )}

        {activeTab === 'benchmark' && (
          <BenchmarkView
            benchmark={dataset.benchmark}
            meta={dataset.meta}
            maxTokenDistance={maxTokenDistance}
            totalFindingsCount={totalFindingsCount}
            totalOutside128kCount={totalOutside128kCount}
          />
        )}
      </main>

      {!cleanDemo && (
        <footer className="border-t border-slate-400/10 bg-[#070B14] py-4">
          <div className="mx-auto flex max-w-[1440px] flex-col gap-2 px-3 font-mono text-[11px] text-slate-400 sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <p>
              Under Oath · MIT Open Source · Powered by SubQ Savant 1.4 &amp; SubQ Snap 1.3
            </p>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <span>
                Transcript credit:{' '}
                <a
                  href="https://www.titanicinquiry.org/"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-slate-400 hover:text-cyan-300 hover:underline"
                >
                  Titanic Inquiry Project
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
              </span>
              <span>
                1912 Scans:{' '}
                <a
                  href="https://archive.org/details/titanicdisaster00commgoog"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-slate-400 hover:text-cyan-300 hover:underline"
                >
                  US GPO (Public Domain)
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
              </span>
            </div>
          </div>
        </footer>
      )}

      <ByokModal isOpen={byokOpen} onClose={() => setByokOpen(false)} />
    </div>
  );
}

export default App;
