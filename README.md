# Under Oath — Cross-Examine Thousands of Pages of Sworn Testimony in 1 Request

**Under Oath** is an open-source (MIT) long-context cross-examination engine and interactive web showcase built on **SubQ Savant 1.4** (`4M` context window, prefix caching) and **SubQ Snap 1.3** (calibrated structured triage).

> Drop thousands of pages of sworn depositions, regulatory hearings, or legal transcripts. Load the entire record into **one byte-stable cached prefix** — zero chunking, zero vector index — cross-examine every witness against every other, verify every quote mechanically verbatim at its exact page anchor, and separate true contradictions from different-moment temporal shifts with SubQ Snap 1.3.

- **Interactive Showcase**: [`https://yannabadie.github.io/under-oath/`](https://yannabadie.github.io/under-oath/) *(loads instantaneously with zero API key; optional Bring-Your-Own-Key mode included)*
- **Flagship Corpus**: **2,917 pages** (`2,065,921` real billed tokens, `124` indexed witness spans) from the two official 1912 **Titanic** inquiries — the U.S. Senate Hearings (`1,140` printed pages `1–1152`) and the British Wreck Commissioner's Inquiry (`1,777` testimony pages `Q.1–Q.25624`, closing speeches excluded).
- **Mechanical Verification**: **100% of sworn testimony quotes** displayed in the web application (`54` cross-witness findings across `20/20` lifeboats) are verified verbatim by deterministic Python (`NFKC` normalization, exact anchor matching, witness confirmation, zero LLM-as-a-Judge).

---

## Key Verified Findings (`2,065,921` Tokens, `99.97%` Prefix Cache Hit, `$0.0305` Warm Call)

| Finding | Witnesses & Anchors | Token Distance | Snap 1.3 Triage | Historical Context |
|---|---|---|---|---|
| **Hull Break-Up** | Charles Lightoller (`US p.69` / `UK p.761 Q.14075`) vs. Arthur Bright (`US p.839`) & Frank Osman (`US p.541`) + 6 Senate witnesses | **499,442 – 954,673** (`>128k`) | `direct_contradiction` (`se=0.97, ts=0.01`) | British Inquiry ruled *"The ship did not break in two."* Wreck discovered in two pieces in 1985. |
| **Collapsible C Count** | George Rowe (`US p.520` / `UK p.1004 Q.17643`: `39`) vs. A. V. Pearcey (`UK p.555 Q.10417`: `71`) | **322,701 – 822,740** (`>128k`) | `direct_contradiction` (`se=0.99, ts=0.01`) | Official British Inquiry Report p. 51 printed `71`. |
| **Boat 14 → Boat 12 Transfer** | F. Clench (`US p.636`: `40 to 50` at launch) vs. (`US p.639`: `~60` then `~70` after Lowe's transfer) | `2,381` | **`temporal_shift`** (`se=1.00, ts=1.00`) | **Different moments — NOT a contradiction.** Automatically separated by SubQ Snap 1.3. |
| **Lookout Binoculars** | George Symons (`US p.583`) vs. Charles Lightoller (`UK p.782 Q.14317`) | **943,856** (`>128k`) | `direct_contradiction` (`se=0.99, ts=0.14`) | Cross-inquiry clash on crow's-nest glasses. |
| **Coal Bunker Fire Bulkhead** | Fireman Frederick Barrett (`UK p.169 Q.2307`) vs. Naval Architect Edward Wilding (`UK p.1242 Q.20410`) | **766,941** (`>128k`) | `direct_contradiction` (`se=0.96`) | Red-hot bulkhead vs. *"weep a few bucketsful an hour."* |
| **Total Survivors Count** | Capt. Arthur Rostron (`UK p.1765`: `705`) vs. Capt. Herbert Haddock (`US p.179`: `675`) | **1,939,126** (`>128k`) | **`temporal_shift`** (`se=1.00, ts=0.99`) | Early wireless estimate vs. New York landing count. |

Across the frozen dataset (`apps/web/public/data/findings.json`):
- **54 mechanically verified findings** (`0` unverified quotes), of which **43 (`79.6%`)** span **`> 128,000` tokens** (`max 1,939,126` tokens apart).
- **22 strict direct contradictions** (`same_event >= 0.80` & `temporal_shift <= 0.25` via Snap 1.3), of which **18 (`81.8%`)** sit **`> 128,000` tokens apart**.
- **15 temporal shifts** explicitly separated by SubQ Snap 1.3 so at-sea transfers and evolving counts are never misreported as contradictions.
- **20 / 20 lifeboats (`1–16`, `A–D`)** mapped with verified 1912 sworn quotes and official British Report counts.

---

## How Under Oath Uses SubQ Savant 1.4 & SubQ Snap 1.3

1. **Full-Record Prefix Caching (`subq-savant-1.4`)**:
   - All `2,917` pages (`7.93M` characters, `2,065,921` billed tokens) are serialized once into a byte-stable prefix with explicit `[US p.N]` / `[UK p.N]` page anchors (`prefix_sha256: 8fa763a3969d8981...`).
   - Requests use OpenAI-compatible Chat Completions (`https://api.subq.ai/v1`) with `prompt_cache_key` + `x-session-id` headers, achieving **`99.97%` cache hit rate** (`2,065,152` cached tokens per warm call) at **`$0.0305` median cost per cross-examination sweep** (vs. `$0.21–$0.24` cold load).
   - **Inline UK `Q.<M>` Anchoring**: During our initial pilot, we observed British Inquiry PDF page-header drift at 2.06M tokens (`55%` anchor fidelity even though `87.5%` of quotes were verbatim). Anchoring British citations via inline question numbers (`Q.10417`, `Q.17641`, `Q.14075`) mapped deterministically in Python (`20,715` questions indexed) eliminated page drift and brought verified accuracy to `84–100%` per sweep; every unverified candidate is dropped before output.
2. **Calibrated Temporal & Event Triage (`subq-snap-1.3`)**:
   - Every verified verbatim pair is scored in `~250 ms` via `POST /v1/systemone` (`subq-snap-1.3`, `$0.04/M` input, free output) on three structured decisions: `same_event` (`noul`), `temporal_shift` (`noul`), and `verdict` (`choice`: `direct_contradiction | temporal_shift | partial_discrepancy | not_a_contradiction`).
   - This catches real historical false positives such as Boat 14 → Boat 12 passenger transfers (`temporal_shift = 0.999`) and Rostron vs. Haddock survivor counts (`temporal_shift = 0.993`).

---

## Honest 5-Method Benchmark (Same Model `subq-savant-1.4`, Held-Out 1912 Senate Digest)

To avoid cherry-picking or synthetic benchmarks, we held out the official **1912 U.S. Senate Digest of Testimony** (`USInq.pdf` pp. `1158–1173`, `467` clerk entries, `436` unique `(witness, page)` pairs across `26` topics) and the **British Inquiry Final Report** completely outside the corpus and all indices (enforced by `pytest` anti-leakage canary tests). All five methods ran on `subq-savant-1.4` (`reasoning_effort="high"`, `temperature=1.0`) with identical zero-hint prompts and deterministic zero-LLM scoring:

| Method | Active Window | Calls (Digest) | Cost (Digest) | Blind Digest Recall (Cluster / Raw) | Precision | Digest Verbatim % | Pilot Clashes Verbatim % | Pilot Verified Clashes (`>128k`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **64k Map-Reduce** | 64k chunked (gap-free) | 15 | `$0.165` | **14.22%** (`25.69%` raw) | 24.41% | **98.59%** | **98.33%** | **29** (`22`) |
| **128k + Search** | 128k Hybrid RAG (BM25+vec) | 1 | `$0.033` | **7.57%** (`11.70%` raw) | **30.84%** | **91.71%** | **92.86%** | **18** (`16`) |
| **128k Agent** | 128k `grep` + `read_pages` | 11 | `$0.032` | **6.88%** (`14.45%` raw) | 21.95% | **100.00%** | **86.96%** | **17** (`12`) |
| **Full Record (1 Call)** | **2,065,525 tokens** (cached) | 1 | `$0.036` warm / `$0.239` cold | **4.36%** (`10.09%` raw) | 20.00% | **82.08%** | **55.00%** *(pre-`Q.<M>` fix)* | **4** *(→ **54** verified / **22** direct post-`Q.<M>` cached sweep)* |
| **No Corpus (Memory)** | 0 tokens | 1 | `$0.0004` | **0.00%** | 0.00% | 0.00% | 0.00% | **0** |

**Transparent engineering takeaway**: We publish all five methods openly with raw JSONL receipts (`receipts/pilot_receipts.jsonl`, `receipts/pilot_summary.json`). On a single unguided open-ended Digest pass, multi-call `64k Map-Reduce` (`15` calls, `$0.165`) and focused `128k` pipelines beat a single unguided `2.07M` pass on blind recall and raw page-number anchoring. Where **Full Record 2.07M prefix caching** shines in production is **zero-index interactive cross-examination**: once the `2.07M`-token record is cached (`$0.21`), each targeted cross-inquiry sweep costs **`$0.0305`** (`99.97%` cache hit), requires zero chunking or retrieval orchestration, and links testimonies up to **`1,939,126` tokens apart** across both inquiries with deterministic `Q.<M>` verbatim verification (`54` verified findings, `20/20` lifeboats).

---

## Quick Start & Offline Reproduction (Zero API Key Required)

```bash
# 1. Install the Python engine
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]" numpy

# 2. Verify lint, deterministic hygiene tests, and SHA-256 receipts (0 API calls)
env -u SUBQ_API_KEY -u OPENAI_API_KEY make verify
# Or run the offline SHA-256 & findings replay check directly:
env -u SUBQ_API_KEY -u OPENAI_API_KEY make replay

# 3. Cross-examine ANY local folder of .txt / .md / .pdf sworn transcripts
#    (System prerequisite for local .pdf files only: Poppler `pdftotext`, e.g. `brew install poppler` or `apt install poppler-utils`)
export SUBQ_API_KEY="your-key"
.venv/bin/underoath sweep ./my-depositions/ --out findings.json

# 4. Run the interactive React + Vite web application locally
cd apps/web && npm install && npm run dev
```

---

## Repository Structure

- `packages/engine/` — Python `underoath` CLI & engine (`corpus.py`, `digest_gt.py`, `savant_client.py`, `verifier.py`, `arms.py`, `phase2_sweep.py`, `findings_builder.py`, `tests/`)
- `apps/web/` — Interactive React + Vite + Tailwind web application (Cross-Examination Ribbon, `128k Window` toggle, `20 Lifeboats Deck Map`, Side-by-Side Verbatim & 1912 GPO Scan Viewer, Honest Benchmark Panel, optional BYOK modal)
- `receipts/` — Append-only JSONL API receipts (`pilot_receipts.jsonl`, `phase2_receipts.jsonl`), benchmark summaries, and `SHA256SUMS.txt`

---

## Primary Source Credits & License

- **U.S. Senate Titanic Inquiry (1912)**: Public-domain 1912 U.S. Government Printing Office scans hosted by the [Internet Archive (`titanicdisaster00commgoog`, `NOT_IN_COPYRIGHT`)](https://archive.org/details/titanicdisaster00commgoog).
- **Digitized Transcript PDFs**: Retrieved locally at runtime (never redistributed in Git) from the [Titanic Inquiry Project](https://www.titanicinquiry.org/). Only short mechanically verified quotations (`<= 40` words) and reproducible SHA-256 verification scripts are included in this repository.
- See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) and [`LICENSE`](LICENSE) (MIT License).
