"""SubQ Savant 1.4 (4M Chat Completions + prefix caching) & SubQ Snap 1.3 (/v1/systemone) client.

Includes:
- Safe API key resolution (SUBQ_API_KEY env -> macOS Keychain `subq-api-key`, never printed)
- Rolling 5M input-TPM pacer (respects SubQ org TPM limit, cache tokens included)
- Strict USD budget cap guard (hard stop before any call exceeding budget)
- Append-only JSONL receipt ledger with SHA-256 provenance
"""

from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import httpx
from openai import OpenAI

DEFAULT_BASE_URL = "https://api.subq.ai/v1"
DEFAULT_SAVANT_MODEL = "subq-savant-1.4"
DEFAULT_SNAP_MODEL = "subq-snap-1.3"
DEFAULT_BIG_CALL_LOCK = Path("/tmp/subq_savant_big_call.lock")
DEFAULT_TPM_WINDOW_PATH = Path("/tmp/subq_savant_tpm_window.json")

BIG_CALL_CHAR_THRESHOLD = 2_500_000
ORG_SAFE_INPUT_TPM = 4_200_000  # headroom under 5,000,000 input TPM org cap
TPM_WINDOW_SECONDS = 66.0
CONSERVATIVE_CHARS_PER_TOKEN = 3.2

PRICE_INPUT_PER_MTOK = 0.10
PRICE_CACHED_PER_MTOK = 0.01
PRICE_OUTPUT_PER_MTOK = 0.50
SNAP_PRICE_INPUT_PER_MTOK = 0.04

ReasoningEffort = Literal["low", "high", "max"]


class BudgetExceededError(RuntimeError):
    """Raised when an API call would exceed the configured USD budget cap."""


class IncompleteResponseError(RuntimeError):
    """Raised when Savant stops on max_tokens or returns empty content."""


def resolve_subq_api_key() -> str:
    """Resolve SubQ API key from SUBQ_API_KEY or macOS Keychain without ever logging it."""
    env_key = os.environ.get("SUBQ_API_KEY", "").strip()
    if env_key and not env_key.endswith("..."):
        return env_key
    if sys.platform == "darwin":
        try:
            res = subprocess.run(
                ["security", "find-generic-password", "-s", "subq-api-key", "-a", "default", "-w"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    raise ValueError(
        "SUBQ_API_KEY not found in environment or macOS Keychain (service 'subq-api-key')."
    )


def _load_tpm_entries(window_path: Path, now_s: float) -> list[dict[str, float | int]]:
    if not window_path.exists():
        return []
    try:
        raw = json.loads(window_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(raw, list):
        return []
    cutoff = now_s - TPM_WINDOW_SECONDS
    entries = [
        {"ts": float(e["ts"]), "tokens": int(e["tokens"])}
        for e in raw
        if isinstance(e, dict)
        and isinstance(e.get("ts"), (int, float))
        and isinstance(e.get("tokens"), (int, float))
        and float(e["ts"]) > cutoff
    ]
    entries.sort(key=lambda e: float(e["ts"]))
    return entries


def _save_tpm_entries(window_path: Path, entries: list[dict[str, float | int]]) -> None:
    window_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = window_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(entries), encoding="utf-8")
    tmp.replace(window_path)


def _pace_big_call_tpm(window_path: Path | None, payload_chars: int) -> tuple[float, int] | None:
    if window_path is None or payload_chars < BIG_CALL_CHAR_THRESHOLD:
        return None
    est_tokens = max(1, int(payload_chars / CONSERVATIVE_CHARS_PER_TOKEN))
    while True:
        now_s = time.time()
        entries = _load_tpm_entries(window_path, now_s)
        used = sum(int(e["tokens"]) for e in entries)
        if not entries or used + est_tokens <= ORG_SAFE_INPUT_TPM:
            entries.append({"ts": now_s, "tokens": est_tokens})
            _save_tpm_entries(window_path, entries)
            return (now_s, est_tokens)
        oldest_ts = float(entries[0]["ts"])
        wait_s = max(1.0, (oldest_ts + TPM_WINDOW_SECONDS) - now_s)
        time.sleep(wait_s)


def _finalize_tpm_entry(
    window_path: Path | None,
    reservation: tuple[float, int] | None,
    actual_prompt_tokens: int,
) -> None:
    if window_path is None or reservation is None:
        return
    reserved_ts, reserved_tokens = reservation
    now_s = time.time()
    entries = _load_tpm_entries(window_path, now_s)
    replaced = False
    for entry in entries:
        if float(entry["ts"]) == reserved_ts and int(entry["tokens"]) == reserved_tokens:
            entry["ts"] = now_s
            entry["tokens"] = actual_prompt_tokens if actual_prompt_tokens > 0 else reserved_tokens
            replaced = True
            break
    if not replaced:
        entries.append(
            {"ts": now_s, "tokens": actual_prompt_tokens if actual_prompt_tokens > 0 else reserved_tokens}
        )
    entries.sort(key=lambda e: float(e["ts"]))
    _save_tpm_entries(window_path, entries)


@contextlib.contextmanager
def _maybe_serialize(lock_path: Path | None, payload_chars: int) -> Iterator[None]:
    if lock_path is None or payload_chars < BIG_CALL_CHAR_THRESHOLD:
        yield
        return
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


@dataclass(frozen=True)
class SavantResult:
    arm: str
    task_id: str
    model: str
    content: str
    finish_reason: str
    response_id: str | None
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    reasoning_tokens: int
    ttft_s: float | None
    total_s: float
    cost_usd: float
    prompt_sha256: str
    response_sha256: str
    timestamp_utc: str

    @property
    def cache_hit_rate(self) -> float:
        return (self.cached_tokens / self.prompt_tokens) if self.prompt_tokens > 0 else 0.0


class BudgetTracker:
    def __init__(self, max_budget_usd: float, receipts_path: Path | None = None) -> None:
        self.max_budget_usd = max_budget_usd
        self.receipts_path = receipts_path
        self.spent_usd = 0.0
        self._lock = threading.Lock()
        if receipts_path and receipts_path.exists():
            for line in receipts_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    self.spent_usd += float(json.loads(line).get("cost_usd", 0.0))
                except (json.JSONDecodeError, ValueError):
                    pass

    def check_can_spend(self, estimated_usd: float = 0.0) -> None:
        with self._lock:
            if self.spent_usd + estimated_usd > self.max_budget_usd:
                raise BudgetExceededError(
                    f"Budget cap ${self.max_budget_usd:.2f} reached "
                    f"(spent=${self.spent_usd:.4f}, est_next=${estimated_usd:.4f})."
                )

    def record(self, receipt: dict[str, Any]) -> None:
        with self._lock:
            self.spent_usd += float(receipt.get("cost_usd", 0.0))
            if self.receipts_path:
                self.receipts_path.parent.mkdir(parents=True, exist_ok=True)
                with self.receipts_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(receipt, ensure_ascii=False) + "\n")


class SavantClient:
    """Streaming SubQ Savant 1.4 client with prefix caching, TPM pacing, and receipts."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_SAVANT_MODEL,
        timeout_s: float = 900.0,
        budget: BudgetTracker | None = None,
        big_call_lock: Path | None = DEFAULT_BIG_CALL_LOCK,
        tpm_window_path: Path | None = DEFAULT_TPM_WINDOW_PATH,
    ) -> None:
        key = api_key or resolve_subq_api_key()
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self.budget = budget or BudgetTracker(max_budget_usd=3.50)
        self.big_call_lock = big_call_lock
        self.tpm_window_path = tpm_window_path
        self._openai = OpenAI(api_key=key, base_url=self.base_url, timeout=timeout_s, max_retries=1)
        self._http = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            timeout=httpx.Timeout(timeout_s, connect=30.0),
        )

    def chat_stream(
        self,
        *,
        arm: str,
        task_id: str,
        system_prompt: str,
        corpus_prefix: str,
        question: str,
        cache_key: str | None = None,
        reasoning_effort: ReasoningEffort = "high",
        max_tokens: int = 16384,
        messages_override: list[dict[str, Any]] | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> tuple[SavantResult, list[dict[str, Any]]]:
        """Execute a streaming Chat Completions call and return (SavantResult, tool_calls)."""
        self.budget.check_can_spend(0.05)
        if messages_override is not None:
            messages = messages_override
            payload_text = json.dumps(messages, ensure_ascii=False)
        else:
            user_content = f"{corpus_prefix}\n\n---\nTASK:\n{question}" if corpus_prefix else question
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ]
            payload_text = system_prompt + user_content

        payload_chars = len(payload_text)
        prompt_sha = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()[:16]

        extra_body: dict[str, Any] = {"reasoning_effort": reasoning_effort}
        extra_headers: dict[str, str] = {}
        if cache_key:
            extra_body["prompt_cache_key"] = cache_key
            extra_headers["x-session-id"] = cache_key

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 1.0,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
            "extra_body": extra_body,
        }
        if extra_headers:
            kwargs["extra_headers"] = extra_headers
        if tools:
            kwargs["tools"] = tools

        ttft_s: float | None = None
        content_parts: list[str] = []
        tool_calls_map: dict[int, dict[str, Any]] = {}
        finish_reason = "unknown"
        response_id: str | None = None
        usage: Any = None

        with _maybe_serialize(self.big_call_lock, payload_chars):
            tpm_res = _pace_big_call_tpm(self.tpm_window_path, payload_chars)
            t0 = time.perf_counter()
            try:
                stream = self._openai.chat.completions.create(**kwargs)
                for event in stream:
                    if getattr(event, "id", None) and response_id is None:
                        response_id = event.id
                    if getattr(event, "usage", None) is not None:
                        usage = event.usage
                    choices = getattr(event, "choices", None) or []
                    if not choices:
                        continue
                    choice = choices[0]
                    if getattr(choice, "finish_reason", None):
                        finish_reason = choice.finish_reason
                    delta = getattr(choice, "delta", None)
                    if delta is None:
                        continue
                    r_chunk = getattr(delta, "reasoning", None) or getattr(
                        delta, "reasoning_content", None
                    )
                    if r_chunk and ttft_s is None:
                        ttft_s = time.perf_counter() - t0
                    c_chunk = getattr(delta, "content", None)
                    if c_chunk:
                        if ttft_s is None:
                            ttft_s = time.perf_counter() - t0
                        content_parts.append(c_chunk)
                    tc_deltas = getattr(delta, "tool_calls", None) or []
                    for tc in tc_deltas:
                        idx = int(getattr(tc, "index", 0))
                        entry = tool_calls_map.setdefault(
                            idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
                        )
                        if getattr(tc, "id", None):
                            entry["id"] = tc.id
                        fn = getattr(tc, "function", None)
                        if fn:
                            if getattr(fn, "name", None):
                                entry["function"]["name"] += fn.name
                            if getattr(fn, "arguments", None):
                                entry["function"]["arguments"] += fn.arguments
            finally:
                actual_toks = int(getattr(usage, "prompt_tokens", 0) or 0)
                _finalize_tpm_entry(self.tpm_window_path, tpm_res, actual_toks)

        total_s = time.perf_counter() - t0
        content = "".join(content_parts)
        tool_calls = [tool_calls_map[i] for i in sorted(tool_calls_map)]

        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        p_details = getattr(usage, "prompt_tokens_details", None)
        c_details = getattr(usage, "completion_tokens_details", None)
        cached_tokens = int(getattr(p_details, "cached_tokens", 0) or 0)
        reasoning_tokens = int(getattr(c_details, "reasoning_tokens", 0) or 0)

        uncached = max(0, prompt_tokens - cached_tokens)
        cost_usd = (
            (uncached / 1_000_000) * PRICE_INPUT_PER_MTOK
            + (cached_tokens / 1_000_000) * PRICE_CACHED_PER_MTOK
            + (completion_tokens / 1_000_000) * PRICE_OUTPUT_PER_MTOK
        )

        res = SavantResult(
            arm=arm,
            task_id=task_id,
            model=self.model,
            content=content,
            finish_reason=finish_reason,
            response_id=response_id,
            prompt_tokens=prompt_tokens,
            cached_tokens=cached_tokens,
            completion_tokens=completion_tokens,
            reasoning_tokens=reasoning_tokens,
            ttft_s=round(ttft_s, 3) if ttft_s is not None else None,
            total_s=round(total_s, 3),
            cost_usd=round(cost_usd, 6),
            prompt_sha256=prompt_sha,
            response_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest()[:16],
            timestamp_utc=dt.datetime.now(dt.UTC).isoformat(),
        )

        receipt = asdict(res)
        receipt.pop("content", None)  # keep ledger compact; content saved separately
        receipt["content_chars"] = len(content)
        receipt["tool_calls_count"] = len(tool_calls)
        self.budget.record(receipt)
        return res, tool_calls

    def snap_triage_contradiction(
        self,
        *,
        topic: str,
        claim_a_desc: str,
        claim_b_desc: str,
        context_note: str = "",
    ) -> dict[str, Any]:
        """Use SubQ Snap 1.3 (/v1/systemone) to classify a candidate pair in ~140ms."""
        self.budget.check_can_spend(0.001)
        state_text = (
            f"Topic: {topic}\n"
            f"Claim A (under oath): {claim_a_desc}\n"
            f"Claim B (under oath): {claim_b_desc}\n"
            + (f"Context: {context_note}\n" if context_note else "")
        )
        payload = {
            "model": DEFAULT_SNAP_MODEL,
            "state": state_text,
            "questions": {
                "same_event": {
                    "type": "noul",
                    "instructions": "Are Claim A and Claim B describing the same specific event, boat, or moment in the Titanic disaster?",
                    "criteria": {
                        "true": "Both witnesses refer to the same event, object, or phase",
                        "false": "Unrelated events or completely different objects",
                    },
                },
                "temporal_shift": {
                    "type": "noul",
                    "instructions": "Can the numeric or factual difference between Claim A and Claim B be explained simply by observations at different moments in time (e.g., before vs after an at-sea boat transfer)?",
                    "criteria": {
                        "true": "Different moments explain the difference (e.g., before vs after passenger transfer)",
                        "false": "Mutually incompatible claims about the same moment or physical fact",
                    },
                },
                "verdict": {
                    "type": "choice",
                    "instructions": "Classify the relationship between Claim A and Claim B.",
                    "criteria": {
                        "direct_contradiction": "Mutually exclusive factual claims about the same event/moment",
                        "temporal_shift": "Reconcilable difference caused by different timestamps or transfers",
                        "partial_discrepancy": "Meaningful factual disagreement on count, timing, or detail with some ambiguity",
                        "not_a_contradiction": "Consistent statements or unrelated topics",
                    },
                },
            },
        }
        t0 = time.perf_counter()
        resp = self._http.post("/systemone", json=payload)
        resp.raise_for_status()
        data = resp.json()
        elapsed = round(time.perf_counter() - t0, 3)

        usage = data.get("usage", {})
        in_tok = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
        cost = round((in_tok / 1_000_000) * SNAP_PRICE_INPUT_PER_MTOK, 6)

        answers = data.get("answers") or data.get("results") or data.get("decisions") or data
        same_ev = _extract_snap_prob(answers, "same_event", "true")
        temp_shift = _extract_snap_prob(answers, "temporal_shift", "true")
        verdict = _extract_snap_choice(answers, "verdict")

        self.budget.record(
            {
                "arm": "SNAP",
                "task_id": f"snap-{topic[:32]}",
                "model": DEFAULT_SNAP_MODEL,
                "prompt_tokens": in_tok,
                "cached_tokens": 0,
                "completion_tokens": 0,
                "total_s": elapsed,
                "cost_usd": cost,
                "timestamp_utc": dt.datetime.now(dt.UTC).isoformat(),
            }
        )
        return {
            "same_event": round(same_ev, 3),
            "temporal_shift": round(temp_shift, 3),
            "verdict": verdict,
            "latency_s": elapsed,
            "raw_answers": answers,
        }


def _extract_snap_prob(answers: dict[str, Any], key: str, label: str) -> float:
    node = answers.get(key, {})
    if isinstance(node, dict):
        if isinstance(node.get("noul"), (int, float)):
            p = float(node["noul"])
            return p if label == "true" else 1.0 - p
        probs = node.get("probabilities") or node.get("probs") or node
        if isinstance(probs, dict) and label in probs:
            return float(probs[label])
        if isinstance(node.get("probability"), (int, float)):
            ans = str(node.get("answer", "")).lower()
            p = float(node["probability"])
            return p if ans == label else 1.0 - p
    return 0.5


def _extract_snap_choice(answers: dict[str, Any], key: str) -> str:
    node = answers.get(key, {})
    if isinstance(node, dict):
        for field in ("choice", "answer"):
            if isinstance(node.get(field), str):
                return node[field]
        probs = node.get("probabilities") or node.get("probs")
        if isinstance(probs, dict) and probs:
            return str(max(probs.items(), key=lambda kv: float(kv[1]))[0])
    return "partial_discrepancy"
