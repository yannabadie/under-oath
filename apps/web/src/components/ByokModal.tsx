import { Check, Copy, KeyRound, ShieldCheck, Terminal, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

interface ByokModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const CLI_SNIPPET = `# Cross-examine your own transcripts with your SubQ key
export SUBQ_API_KEY="your-subq-key"
.venv/bin/underoath sweep ./transcripts/ --out findings.json

# Or replay and verify the recorded 1912 Titanic dataset offline
make replay`;

export function ByokModal({ isOpen, onClose }: ByokModalProps) {
  const [copied, setCopied] = useState(false);
  const closeBtnRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!isOpen) return;
    closeBtnRef.current?.focus();

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose();
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  async function handleCopyCli() {
    try {
      await navigator.clipboard.writeText(CLI_SNIPPET);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="byok-modal-title"
      data-testid="byok-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="animate-panel-enter w-full max-w-xl rounded-xl border border-slate-400/20 bg-[#0B1120] p-5 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-slate-400/15 pb-3">
          <div>
            <h2
              id="byok-modal-title"
              className="flex items-center gap-2 text-base font-semibold text-slate-50"
            >
              <KeyRound className="h-4 w-4 text-cyan-400" aria-hidden="true" />
              Run Under Oath Locally (BYOK CLI &amp; Offline Replay)
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Cross-examine your own transcripts with SubQ Savant 1.4 from the local CLI,
              or replay the verified 1912 Titanic record offline.
            </p>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            aria-label="Close modal"
            onClick={onClose}
            className="cursor-pointer rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* Local CLI BYOK & Offline Replay */}
        <div className="mt-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-mono text-xs font-semibold text-cyan-300">
              <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
              Local CLI Commands
            </span>
            <button
              type="button"
              onClick={handleCopyCli}
              className="inline-flex cursor-pointer items-center gap-1 rounded border border-slate-400/20 bg-[#10192D] px-2 py-1 font-mono text-[11px] text-slate-200 hover:border-cyan-400/50"
            >
              {copied ? (
                <>
                  <Check className="h-3 w-3 text-emerald-400" aria-hidden="true" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" aria-hidden="true" />
                  Copy
                </>
              )}
            </button>
          </div>
          <pre className="overflow-x-auto rounded-lg border border-slate-400/15 bg-[#070B14] p-3 font-mono text-[11px] leading-relaxed text-slate-200">
            <code>{CLI_SNIPPET}</code>
          </pre>
        </div>

        <div className="mt-4 flex items-start gap-2 rounded-lg border border-emerald-500/20 bg-emerald-500/8 p-3 text-[11px] leading-relaxed text-slate-300">
          <ShieldCheck
            className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400"
            aria-hidden="true"
          />
          <p>
            No API keys are ever entered, transmitted, or stored in this browser app. Run{' '}
            <code className="font-mono text-cyan-200">underoath sweep</code> locally with
            your own <code className="font-mono text-cyan-200">SUBQ_API_KEY</code>, or run{' '}
            <code className="font-mono text-cyan-200">make replay</code> to verify the
            recorded 2.07M-token Titanic 1912 dataset completely offline.
          </p>
        </div>
      </div>
    </div>
  );
}
