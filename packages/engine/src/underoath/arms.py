"""Symmetric 5-arm benchmark harness on SubQ Savant 1.4 (only context window changes).

All five arms call `subq-savant-1.4` with identical `reasoning_effort="high"`,
`temperature=1.0`, identical output JSON schema, identical `N_max` entry ceiling,
and zero topic hints:
  - A: Full Record (2.0M+ tokens, 1 cached prefix call per task)
  - R: 128k Hybrid RAG (BM25 + char/word TF-IDF cosine RRF, >=15% overlap, ~115k tokens)
  - G: 128k Tool Agent (grep + read_pages, up to 20 turns, FIFO pruned <= 128k tokens)
  - M: 64k Map-Reduce (gap-free 64k slices -> Map extraction -> <=128k Reduce)
  - Z: No Corpus (0 tokens, pure memory control)
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi

from .corpus import CorpusBundle, PageRecord
from .savant_client import SavantClient, SavantResult

CHARS_PER_TOKEN_EST = 3.85
WINDOW_128K_CHARS = int(116_000 * CHARS_PER_TOKEN_EST)  # ~446k chars safely inside 128k tokens
SLICE_64K_CHARS = int(58_000 * CHARS_PER_TOKEN_EST)  # ~223k chars safely inside 64k tokens

DIGEST_N_MAX = 220
CONTRADICTION_N_MAX = 35

SYSTEM_PROMPT = (
    "You are a meticulous historical legal analyst examining official 1912 sworn testimony "
    "from public maritime inquiries. Use respectful, neutral judicial language ('diverging "
    "accounts', 'conflicting testimony' — never accuse witnesses of lying). "
    "Every quote MUST be copied strictly verbatim (8 to 35 words; never fewer than 6 words — "
    "if a witness's answer is short, include the immediately preceding question or surrounding "
    "sentence verbatim from the same page so the excerpt is 8 to 35 words) from the exact "
    "cited page anchor. Return ONLY valid JSON conforming strictly to the requested schema."
)


def build_blind_digest_prompt(n_max: int = DIGEST_N_MAX) -> str:
    """Symmetric zero-hint prompt for blind reconstruction of the 1912 US Senate Digest."""
    return (
        "TASK: Reconstruct a comprehensive, multi-topic Digest of Testimony from the U.S. Senate "
        "Hearings (`[US p.1]` through `[US p.1152]`) WITHOUT being given any topic list.\n\n"
        "Instructions:\n"
        "1. Identify all major factual subjects, disputed events, operations, signals, "
        "warnings, equipment, procedures, and survivor observations testified to across the entire "
        "U.S. Senate record (pages 1 through 1152).\n"
        "2. Group entries by clear topic name so that each topic links AT LEAST TWO distinct "
        "witnesses who testified about that subject.\n"
        f"3. Emit between 100 and {n_max} distinct `(witness, us_page)` entries maximizing broad "
        "coverage across ALL witnesses and ALL pages of the U.S. Senate record.\n"
        "4. CRITICAL ANCHOR & QUOTE RULE: For EVERY entry, copy an exact verbatim quote "
        "(6 to 18 words — never fewer than 6 words; include the preceding question if needed) "
        "and cite the EXACT integer page number from the bracketed `[US p.N]` tag printed "
        "immediately ABOVE that quote in the transcript (never guess or approximate page numbers).\n"
        "5. Keep internal reasoning brief and focused (<8,000 reasoning tokens) so you immediately "
        "output the complete valid JSON without running out of output tokens.\n\n"
        "Return ONLY valid JSON with this exact schema:\n"
        '{"entries": [{"topic": "short topic name", "witness": "Witness Full Name", '
        '"page": 1, "quote": "exact verbatim quote of 6 to 18 words from [US p.1]"}]}'
    )


def build_contradictions_prompt(n_max: int = CONTRADICTION_N_MAX) -> str:
    """Symmetric zero-hint prompt for cross-witness factual contradictions across US + UK."""
    return (
        "TASK: Cross-examine ALL sworn witnesses across BOTH the U.S. Senate (`[US p.N]`) and "
        "British Inquiry (`[UK p.N]`) transcripts to surface direct factual contradictions between "
        "two witnesses testifying about the same event, vessel, order, count, timing, or observation.\n\n"
        "Instructions:\n"
        f"1. Emit between 20 and {n_max} distinct cross-witness factual clashes spanning the full "
        "breadth of both inquiries (both within-inquiry and cross-inquiry US-vs-UK discrepancies).\n"
        "2. Prioritize substantive, non-obvious factual clashes where the two testimonies sit far "
        "apart in the record (different hearing days or different inquiries, >128k tokens apart "
        "when present) rather than only repeating the most famous headlines.\n"
        "3. Include notable numerical discrepancies across different witnesses (and clearly note "
        "in `context_note` if counts may reflect different timestamps or boat transfers).\n"
        "4. CRITICAL ANCHOR & QUOTE RULE: For EVERY claim, copy an exact verbatim quote "
        "(6 to 25 words — never fewer than 6 words) and copy the EXACT bracketed `[US p.N]` or "
        "`[UK p.N]` page number printed immediately ABOVE that quote (never confuse British "
        "question numbers like 14055 or other page numbers with the `[UK p.N]` tag).\n"
        "5. Keep internal reasoning brief and focused (<10,000 reasoning tokens) so you output "
        "all 20-35 items cleanly in valid JSON.\n\n"
        "Return ONLY valid JSON with this exact schema:\n"
        '{"contradictions": [{"id": "short-slug", "topic": "short topic", '
        '"headline": "concise neutral title (<= 8 words)", '
        '"claim_a": {"witness_name": "Full Name", "inquiry": "US", "page": 1, '
        '"quote": "exact verbatim quote 6-25 words"}, '
        '"claim_b": {"witness_name": "Full Name", "inquiry": "UK", "page": 10, '
        '"quote": "exact verbatim quote 6-25 words"}, '
        '"context_note": "1-sentence neutral note on whether same moment or possible time shift"}]}'
    )


def extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Robustly parse a JSON object from model output (handles fences & minor truncation)."""
    text = raw_text.strip()
    if "```" in text:
        m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
        if m:
            text = m.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidate = text[start : end + 1]
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            # Attempt recovery by stripping trailing commas
            cleaned = re.sub(r",\s*([}\]])", r"\1", candidate)
            try:
                obj = json.loads(cleaned)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
    # Fallback: extract individual JSON objects from array items
    items: list[dict[str, Any]] = []
    for m in re.finditer(r"\{[^{}]+\}", text):
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict):
                items.append(obj)
        except json.JSONDecodeError:
            continue
    if items:
        if any("claim_a" in it for it in items):
            return {"contradictions": items}
        return {"entries": items}
    return {}


@dataclass(frozen=True)
class Chunk:
    idx: int
    inquiry: str
    witness_hint: str
    page_start: int
    page_end: int
    text: str


class HybridRetriever:
    """Fair BM25 + TF-IDF cosine dense-projection hybrid retriever with >=15% overlap."""

    def __init__(self, bundle: CorpusBundle, *, inquiry_filter: str | None = None) -> None:
        pages = [
            p for p in bundle.pages
            if inquiry_filter is None or p.inquiry == inquiry_filter.upper()
        ]
        self.chunks: list[Chunk] = []
        # 2-page chunks with 1-page stride = 50% overlap (>= 15% requirement)
        witness_by_page: dict[tuple[str, int], str] = {}
        for w in bundle.witnesses:
            for pno in range(w.page_start, min(w.page_end + 1, w.page_start + 120)):
                witness_by_page.setdefault((w.inquiry, pno), w.name)

        for i in range(0, len(pages), 1):
            p1 = pages[i]
            p2 = pages[i + 1] if i + 1 < len(pages) and pages[i + 1].inquiry == p1.inquiry else None
            whint = witness_by_page.get((p1.inquiry, p1.page_num), "Sworn Testimony")
            if p2:
                header = f"[{p1.inquiry} | {whint} | p.{p1.page_num}-{p2.page_num}]\n"
                txt = f"{header}{p1.anchor}\n{p1.text}\n\n{p2.anchor}\n{p2.text}"
                p_end = p2.page_num
            else:
                header = f"[{p1.inquiry} | {whint} | p.{p1.page_num}]\n"
                txt = f"{header}{p1.anchor}\n{p1.text}"
                p_end = p1.page_num
            self.chunks.append(
                Chunk(
                    idx=len(self.chunks),
                    inquiry=p1.inquiry,
                    witness_hint=whint,
                    page_start=p1.page_num,
                    page_end=p_end,
                    text=txt,
                )
            )

        self._tok_docs = [re.findall(r"[a-z0-9]+", c.text.lower()) for c in self.chunks]
        self._bm25 = BM25Okapi(self._tok_docs)

        # Lightweight single-threaded TF-IDF hashed dense vectors (dim=256) for genuine RRF fusion
        self._dim = 256
        n_docs = len(self._tok_docs)
        df: Counter[str] = Counter()
        for doc in self._tok_docs:
            for tok in set(doc):
                df[tok] += 1
        self._idf = {tok: math.log((n_docs + 1) / (cnt + 1)) + 1.0 for tok, cnt in df.items()}
        mat = np.zeros((n_docs, self._dim), dtype=np.float32)
        for i, doc in enumerate(self._tok_docs):
            tf = Counter(doc)
            for tok, cnt in tf.items():
                bucket = hash(tok) % self._dim
                mat[i, bucket] += (1.0 + math.log(cnt)) * self._idf.get(tok, 1.0)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self._dense_mat = mat / norms

    def _embed_query(self, query: str) -> np.ndarray:
        vec = np.zeros(self._dim, dtype=np.float32)
        toks = re.findall(r"[a-z0-9]+", query.lower())
        for tok, cnt in Counter(toks).items():
            bucket = hash(tok) % self._dim
            vec[bucket] += (1.0 + math.log(cnt)) * self._idf.get(tok, 1.0)
        n = float(np.linalg.norm(vec))
        return vec / n if n > 0 else vec

    def retrieve_budgeted_context(
        self, queries: list[str], *, max_chars: int = WINDOW_128K_CHARS
    ) -> tuple[str, int]:
        """Fuse BM25 + dense cosine via Reciprocal Rank Fusion and fill ~110k-128k tokens."""
        rrf_scores = np.zeros(len(self.chunks), dtype=np.float64)
        k_rrf = 60.0
        for q in queries:
            q_toks = re.findall(r"[a-z0-9]+", q.lower())
            bm_scores = np.asarray(self._bm25.get_scores(q_toks), dtype=np.float64)
            bm_order = np.argsort(-bm_scores)
            q_vec = self._embed_query(q)
            dense_scores = self._dense_mat @ q_vec
            dense_order = np.argsort(-dense_scores)
            for rank, doc_idx in enumerate(bm_order[:250], start=1):
                rrf_scores[doc_idx] += 1.0 / (k_rrf + rank)
            for rank, doc_idx in enumerate(dense_order[:250], start=1):
                rrf_scores[doc_idx] += 1.0 / (k_rrf + rank)

        ranked = np.argsort(-rrf_scores)
        selected_chunks: list[Chunk] = []
        used_pages: set[tuple[str, int]] = set()
        total_chars = 0
        for idx in ranked:
            ch = self.chunks[int(idx)]
            # Avoid duplicating identical pages while keeping overlapping neighbors clean
            key = (ch.inquiry, ch.page_start)
            if key in used_pages:
                continue
            if total_chars + len(ch.text) + 4 > max_chars:
                if total_chars >= int(max_chars * 0.90):
                    break
                continue
            selected_chunks.append(ch)
            used_pages.add(key)
            total_chars += len(ch.text) + 4

        # Sort chronologically by inquiry and page number for readable context
        selected_chunks.sort(key=lambda c: (0 if c.inquiry == "US" else 1, c.page_start))
        return "\n\n".join(c.text for c in selected_chunks), len(selected_chunks)


def run_arm_a_full(
    client: SavantClient,
    bundle: CorpusBundle,
    *,
    task_id: str,
    question: str,
    cache_key: str = "under-oath-titanic-full-v1",
) -> tuple[dict[str, Any], SavantResult]:
    """Full Record (2.0M+ tokens) in 1 cached Chat Completions call."""
    res, _ = client.chat_stream(
        arm="A",
        task_id=task_id,
        system_prompt=SYSTEM_PROMPT,
        corpus_prefix=bundle.prefix_text,
        question=question,
        cache_key=cache_key,
        reasoning_effort="high",
        max_tokens=65536,
    )
    return extract_json_payload(res.content), res


def run_arm_z_memory(
    client: SavantClient,
    *,
    task_id: str,
    question: str,
) -> tuple[dict[str, Any], SavantResult]:
    """No Corpus: 0-token memory control (identical prompt, no corpus)."""
    mem_q = (
        "NOTE: No transcript text is attached (0-token memory-only baseline). "
        "Answer to the best of your parametric memory using the exact JSON schema below.\n\n"
        + question
    )
    res, _ = client.chat_stream(
        arm="Z",
        task_id=task_id,
        system_prompt=SYSTEM_PROMPT,
        corpus_prefix="",
        question=mem_q,
        cache_key=None,
        reasoning_effort="high",
        max_tokens=65536,
    )
    return extract_json_payload(res.content), res


def run_arm_r_hybrid_rag(
    client: SavantClient,
    bundle: CorpusBundle,
    *,
    task_id: str,
    question: str,
    inquiry_filter: str | None = None,
) -> tuple[dict[str, Any], SavantResult]:
    """128k + Search: 128k Hybrid RAG (BM25 + dense vector RRF) using generic domain queries (zero Digest hints)."""
    retriever = HybridRetriever(bundle, inquiry_filter=inquiry_filter)
    # Generic discovery queries derived solely from the task prompt (zero Digest topic hints)
    generic_queries = [
        "sworn testimony witness account disaster sinking ship",
        "lifeboat lowered passengers crew count number capacity",
        "contradiction disagreement officer order command testimony",
        "collision impact iceberg speed warning bridge watch",
        "wireless distress message signal lights steamer seen",
        "third class steerage passengers women children deck",
    ]
    ctx_text, n_chunks = retriever.retrieve_budgeted_context(generic_queries, max_chars=WINDOW_128K_CHARS)
    prefix = f"=== RETRIEVED EXCERPTS ({n_chunks} overlapping chunks, <=128k window) ===\n\n{ctx_text}"
    res, _ = client.chat_stream(
        arm="R",
        task_id=task_id,
        system_prompt=SYSTEM_PROMPT,
        corpus_prefix=prefix,
        question=question,
        cache_key=None,
        reasoning_effort="high",
        max_tokens=65536,
    )
    return extract_json_payload(res.content), res


def run_arm_g_tool_agent(
    client: SavantClient,
    bundle: CorpusBundle,
    *,
    task_id: str,
    question: str,
    max_turns: int = 20,
    inquiry_scope: str = "ALL",
) -> tuple[dict[str, Any], list[SavantResult]]:
    """128k Agent: Fair 128k Tool Agent with grep + read_pages, up to 20 turns, FIFO pruned <=128k."""
    tools = [
        {
            "type": "function",
            "function": {
                "name": "grep",
                "description": "Case-insensitive regex search across transcript pages. Returns matching [US p.N]/[UK p.N] anchors and surrounding lines.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "Regex or keyword pattern"},
                        "inquiry": {"type": "string", "enum": ["US", "UK", "ALL"], "default": inquiry_scope},
                        "max_results": {"type": "integer", "default": 25},
                    },
                    "required": ["pattern"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_pages",
                "description": "Read consecutive full transcript pages (up to 6 pages per call) by inquiry and page range.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "inquiry": {"type": "string", "enum": ["US", "UK"]},
                        "start_page": {"type": "integer"},
                        "end_page": {"type": "integer"},
                    },
                    "required": ["inquiry", "start_page", "end_page"],
                },
            },
        },
    ]

    def _exec_grep(args: dict[str, Any]) -> str:
        pat = str(args.get("pattern", "")).strip()
        inq = str(args.get("inquiry", inquiry_scope)).upper()
        lim = min(40, max(5, int(args.get("max_results", 25))))
        if not pat:
            return "Error: empty pattern"
        try:
            rx = re.compile(pat, re.IGNORECASE)
        except re.error:
            rx = re.compile(re.escape(pat), re.IGNORECASE)
        hits: list[str] = []
        for p in bundle.pages:
            if inq in ("US", "UK") and p.inquiry != inq:
                continue
            lines = p.text.splitlines()
            for i, line in enumerate(lines):
                if rx.search(line):
                    ctx = " | ".join(lines[max(0, i - 1) : min(len(lines), i + 2)])
                    hits.append(f"{p.anchor}: {ctx[:260]}")
                    break
            if len(hits) >= lim:
                break
        return "\n".join(hits) if hits else f"No matches for pattern {pat!r}."

    def _exec_read_pages(args: dict[str, Any]) -> str:
        inq = str(args.get("inquiry", "US")).upper()
        s = int(args.get("start_page", 1))
        e = min(s + 5, int(args.get("end_page", s + 2)))
        out: list[str] = []
        for pno in range(s, e + 1):
            p = bundle.get_page(inq, pno)
            if p:
                out.append(f"{p.anchor}\n{p.text}")
        return "\n\n".join(out) if out else f"No pages found for {inq} {s}..{e}."

    agent_sys = (
        SYSTEM_PROMPT
        + f"\nYou have tools `grep` and `read_pages` to inspect the 1912 transcripts "
        f"(US pages 1-1152, UK pages 7-1783). You have at most {max_turns} tool turns "
        "within a 128k-token active context window. Investigate thoroughly, then output "
        "your final JSON answer directly with no tool calls."
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": agent_sys},
        {"role": "user", "content": question},
    ]
    results: list[SavantResult] = []
    cache_key = f"under-oath-arm-g-{task_id}"

    for turn in range(1, max_turns + 1):
        # Clean FIFO pruning of oldest tool outputs if serialized messages approach 128k tokens
        while len(json.dumps(messages, ensure_ascii=False)) > WINDOW_128K_CHARS and len(messages) > 4:
            # Drop the oldest assistant+tool exchange after initial prompt
            messages.pop(2)
            while len(messages) > 3 and messages[2].get("role") == "tool":
                messages.pop(2)

        allow_tools = tools if turn < max_turns else None
        if turn == max_turns:
            messages.append(
                {
                    "role": "user",
                    "content": "Final turn reached. Stop calling tools and emit the complete JSON answer now.",
                }
            )
        res, tool_calls = client.chat_stream(
            arm="G",
            task_id=f"{task_id}-t{turn:02d}",
            system_prompt=agent_sys,
            corpus_prefix="",
            question="",
            cache_key=cache_key,
            reasoning_effort="high",
            max_tokens=65536,
            messages_override=messages,
            tools=allow_tools,
        )
        results.append(res)

        if not tool_calls:
            return extract_json_payload(res.content), results

        messages.append(
            {
                "role": "assistant",
                "content": res.content or "",
                "tool_calls": tool_calls,
            }
        )
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            try:
                fn_args = json.loads(tc["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                fn_args = {}
            if fn_name == "grep":
                obs = _exec_grep(fn_args)
            elif fn_name == "read_pages":
                obs = _exec_read_pages(fn_args)
            else:
                obs = f"Unknown tool: {fn_name}"
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"] or f"call_{turn}",
                    "content": obs[:24000],
                }
            )

    return extract_json_payload(results[-1].content if results else ""), results


def run_arm_m_map_reduce(
    client: SavantClient,
    bundle: CorpusBundle,
    *,
    task_id: str,
    question: str,
    mode: str = "digest",
    inquiry_filter: str | None = None,
) -> tuple[dict[str, Any], list[SavantResult]]:
    """64k Map-Reduce: Gap-free 64k-token Map slices -> <=128k Reduce synthesis."""
    pages = [
        p for p in bundle.pages
        if inquiry_filter is None or p.inquiry == inquiry_filter.upper()
    ]
    # Partition pages cleanly into gap-free <=64k token slices
    slices: list[list[PageRecord]] = []
    cur: list[PageRecord] = []
    cur_chars = 0
    for p in pages:
        block_len = len(p.text) + len(p.anchor) + 4
        if cur and cur_chars + block_len > SLICE_64K_CHARS:
            slices.append(cur)
            cur = []
            cur_chars = 0
        cur.append(p)
        cur_chars += block_len
    if cur:
        slices.append(cur)

    results: list[SavantResult] = []
    map_extracts: list[str] = []

    from concurrent.futures import ThreadPoolExecutor

    map_prompt = (
        "MAP STAGE (64k slice): Extract the most important sworn factual statements from this "
        "transcript slice for later cross-examination and Digest compilation. "
        "Return compact JSON: {\"claims\": [{\"topic\": \"short topic\", \"witness\": \"Full Name\", "
        "\"inquiry\": \"US\", \"page\": 1, \"quote\": \"exact verbatim quote 8-30 words\"}]}. "
        "Extract up to 20 high-signal claims covering every witness in this slice."
    )

    def _run_slice(idx_sl: tuple[int, list[PageRecord]]) -> tuple[int, SavantResult, str]:
        idx, sl = idx_sl
        sl_text = "\n\n".join(f"{p.anchor}\n{p.text}" for p in sl)
        res, _ = client.chat_stream(
            arm="M",
            task_id=f"{task_id}-map-{idx:02d}of{len(slices):02d}",
            system_prompt=SYSTEM_PROMPT,
            corpus_prefix=sl_text,
            question=map_prompt,
            cache_key=None,
            reasoning_effort="high",
            max_tokens=16384,
        )
        return idx, res, f"=== SLICE {idx} ({sl[0].anchor}..{sl[-1].anchor}) ===\n{res.content}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        mapped = list(pool.map(_run_slice, list(enumerate(slices, start=1))))
    mapped.sort(key=lambda t: t[0])
    for _idx, res, txt in mapped:
        results.append(res)
        map_extracts.append(txt)

    combined = "\n\n".join(map_extracts)
    if len(combined) > WINDOW_128K_CHARS:
        combined = combined[:WINDOW_128K_CHARS]

    reduce_res, _ = client.chat_stream(
        arm="M",
        task_id=f"{task_id}-reduce",
        system_prompt=SYSTEM_PROMPT,
        corpus_prefix=f"=== MAP STAGE EXTRACTIONS ({len(slices)} slices of <=64k tokens) ===\n\n{combined}",
        question=question,
        cache_key=None,
        reasoning_effort="high",
        max_tokens=65536,
    )
    results.append(reduce_res)
    return extract_json_payload(reduce_res.content), results
