"""Held-out 1912 US Senate Official Digest of Testimony parser & zero-LLM scorer.

The Digest (USInq.pdf pp. 1158-1173, printed pp. 1153-1168) is compiled by the 1912
Senate clerks themselves and is STRICTLY excluded from the model corpus and all RAG/agent
indices. Every arm reconstructs it blind (without topic hints) and is scored purely
deterministically on canonical (witness_surname, printed_page) pairs.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .corpus import DEFAULT_CACHE_DIR

# Known Titanic witness surnames and common rank/title prefixes for clean canonicalization
_TITLES_RE = re.compile(
    r"\b(?:Mr|Mrs|Miss|Capt|Captain|Col|Colonel|Maj|Major|Dr|Sir|Lady|Countess|"
    r"Officer|Second Officer|Third Officer|Fourth Officer|Fifth Officer|"
    r"Quartermaster|Seaman|Lookout|Steward|Fireman|Passenger|Operator|"
    r"Marconi Operator|Master-at-Arms|Greaser|Trimmer|Baker|Clerk|Purser|"
    r"Waiter|Chief|Able Seaman|A\.B\.|Senator|Chairman)\b\.?",
    re.IGNORECASE,
)

# Common non-witness words that appear at the end of Digest lines (ship names, places, etc.)
_NON_WITNESS_TOKENS = {
    "titanic", "carpathia", "californian", "olympic", "baltic", "frankfurt", "caronia",
    "virginian", "birma", "parisian", "mount", "temple", "cape", "race", "new", "york",
    "time", "boat", "boats", "deck", "ship", "steamer", "light", "lights", "ice", "iceberg",
    "water", "rockets", "rocket", "stern", "bow", "port", "starboard", "aft", "forward",
    "collapsible", "lifeboat", "lifeboats", "passengers", "women", "children", "crew",
    "men", "feet", "knots", "miles", "minutes", "hours", "clock", "a.m", "p.m", "none",
    "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "all", "one",
    "half", "full", "speed", "order", "orders", "bell", "bells", "whistle", "alarm",
    "room", "engine", "boiler", "bulkhead", "watertight", "doors", "bridge", "crow", "nest",
    "glasses", "binoculars", "log", "wireless", "message", "messages", "report", "continued",
    "detail", "general", "effect", "point", "calls", "fired", "seen", "vicinity", "sinking",
    "explosions", "admitted", "loading", "stations", "drill", "tests", "weather", "discipline",
    "distinction", "between", "lookout", "searchlights", "distance", "hand", "for",
}


@dataclass(frozen=True)
class DigestEntry:
    topic: str
    raw_text: str
    witness_surname: str | None
    pages: tuple[int, ...]


def canonical_surname(name: str) -> str:
    """Normalize a witness name string to its lowercase canonical surname."""
    cleaned = _TITLES_RE.sub(" ", name)
    cleaned = re.sub(r"[^A-Za-z'\- ]+", " ", cleaned)
    tokens = [t.strip("'-").lower() for t in cleaned.split() if len(t.strip("'-")) >= 2]
    tokens = [t for t in tokens if t not in _NON_WITNESS_TOKENS]
    if not tokens:
        return ""
    return tokens[-1]


def _extract_witness_from_digest_text(text: str) -> str | None:
    """Extract the witness surname from a 1912 Digest entry line."""
    # Prefer text after the last closing quote
    tail = text
    if '"' in text:
        parts = text.rsplit('"', 1)
        if len(parts) == 2 and parts[1].strip():
            tail = parts[1].strip()
    # Strip trailing leader dots
    tail = re.sub(r"[.\u2026_,;:\-]+$", "", tail).strip()
    # Look for explicit Title + Name pattern first
    m = re.search(
        r"(?:Officer|Quartermaster|Seaman|Lookout|Steward|Fireman|Passenger|Capt\.?|Captain|"
        r"Maj\.?|Major|Col\.?|Colonel|Mr\.?|Mrs\.?|Miss|Dr\.?|Sir|Lady|Operator|Baker|"
        r"Greaser|Trimmer|Waiter|Master-at-Arms|Purser)\s+([A-Z][a-zA-Z'\-]+(?:\s+[A-Z][a-zA-Z'\-]+)?)",
        tail,
    )
    if m:
        s = canonical_surname(m.group(1))
        if s:
            return s
    # Fallback: capitalized name at end of tail
    caps = re.findall(r"\b([A-Z][a-z]{2,}(?:'[A-Za-z]+)?)\b", tail)
    for cand in reversed(caps):
        low = cand.lower()
        if low not in _NON_WITNESS_TOKENS:
            return low
    return None


def parse_official_digest(digest_layout_path: Path) -> list[DigestEntry]:
    """Parse `USInq_digest_layout.txt` (pdftotext -layout -f 1158 -l 1173) into entries."""
    lines = digest_layout_path.read_text(encoding="utf-8", errors="replace").replace("\f", "\n").splitlines()
    topic: str | None = None
    entries: list[DigestEntry] = []
    buf = ""

    for line in lines:
        s = line.strip()
        if (
            not s
            or re.match(r"^Page\s+\d+$", s)
            or s in ('"TITANIC" DISASTER.', "_______", "DIGEST OF TESTIMONY.", "PAGE.")
        ):
            continue

        m_head = re.match(
            r"^([A-Z][A-Z0-9 ,.'\"()/-]{2,60}?)(?:\s*-\s*Continued\.?)?:(?:\s+PAGE\.?)?$", s
        )
        if m_head and not re.search(r"\.{3,}", s):
            buf = ""
            topic = re.sub(r"\s*-\s*Continued\.?$", "", m_head.group(1)).strip()
            continue

        m_pages = re.search(r"(?:\.{2,}|\u2026{2,}|\s{4,})([\d,\s\-]+)$", s)
        if m_pages:
            full_entry = (buf + " " + s[: m_pages.start()]).strip()
            buf = ""
            pnums: list[int] = []
            for tok in re.findall(r"\d+(?:-\d+)?", m_pages.group(1)):
                if "-" in tok:
                    a, b = tok.split("-", 1)
                    if a.isdigit() and b.isdigit() and 1 <= int(a) <= 1152 and 1 <= int(b) <= 1152:
                        pnums.append(int(a))
                        if 0 < int(b) - int(a) <= 3:
                            pnums.extend(range(int(a) + 1, int(b) + 1))
                elif tok.isdigit() and 1 <= int(tok) <= 1152:
                    pnums.append(int(tok))
            if pnums and topic:
                surname = _extract_witness_from_digest_text(full_entry)
                entries.append(
                    DigestEntry(
                        topic=topic,
                        raw_text=full_entry,
                        witness_surname=surname,
                        pages=tuple(sorted(set(pnums))),
                    )
                )
        else:
            buf = (buf + " " + s).strip()

    return entries


def build_ground_truth_pairs(entries: list[DigestEntry]) -> set[tuple[str, int]]:
    """Return canonical `(witness_surname, us_printed_page)` pairs from the 1912 Digest."""
    pairs: set[tuple[str, int]] = set()
    for e in entries:
        if e.witness_surname:
            for p in e.pages:
                pairs.add((e.witness_surname, p))
    return pairs


def save_digest_gt(entries: list[DigestEntry], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pairs = sorted(build_ground_truth_pairs(entries))
    topics = sorted({e.topic for e in entries})
    payload = {
        "source": "USInq.pdf pp. 1158-1173 (Official 1912 Senate Digest of Testimony, held-out)",
        "entries_count": len(entries),
        "topics_count": len(topics),
        "topics": topics,
        "unique_witness_page_pairs_count": len(pairs),
        "witness_page_pairs": [[w, p] for w, p in pairs],
        "entries": [asdict(e) for e in entries],
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path


def load_digest_gt(cache_dir: Path = DEFAULT_CACHE_DIR) -> tuple[list[DigestEntry], set[tuple[str, int]]]:
    gt_path = cache_dir / "digest_gt_1912.json"
    if not gt_path.exists():
        entries = parse_official_digest(cache_dir / "USInq_digest_layout.txt")
        save_digest_gt(entries, gt_path)
    data = json.loads(gt_path.read_text(encoding="utf-8"))
    entries = [
        DigestEntry(
            topic=e["topic"],
            raw_text=e["raw_text"],
            witness_surname=e["witness_surname"],
            pages=tuple(e["pages"]),
        )
        for e in data["entries"]
    ]
    pairs = {(w, int(p)) for w, p in data["witness_page_pairs"]}
    return entries, pairs


def score_digest_reconstruction(
    predicted_items: list[dict[str, Any]],
    gt_entries: list[DigestEntry],
    *,
    bundle: Any | None = None,
    measured_total_tokens: int = 2_000_000,
    page_tolerance: int = 1,
    require_verbatim: bool = True,
    require_multi_witness_cluster: bool = True,
) -> dict[str, Any]:
    """Deterministic zero-LLM scoring of predicted `(witness, page)` pairs vs 1912 Digest.

    Enforces:
    1. Canonical witness surname match
    2. Printed US page match within ±`page_tolerance`
    3. If `bundle` provided & `require_verbatim`: quote mechanically verified at US p_pred ± 1
    4. If `require_multi_witness_cluster`: credited pair belongs to a predicted topic/cluster
       linking >= 2 distinct witnesses from the same official Digest topic.
    """
    from .verifier import verify_claim_verbatim

    gt_pairs = build_ground_truth_pairs(gt_entries)
    gt_pair_to_topics: dict[tuple[str, int], set[str]] = {}
    for e in gt_entries:
        if e.witness_surname:
            for p in e.pages:
                gt_pair_to_topics.setdefault((e.witness_surname, p), set()).add(e.topic)

    # Parse and verify every predicted entry
    parsed: list[dict[str, Any]] = []
    quotes_checked = 0
    quotes_verified = 0
    for item in predicted_items:
        w = canonical_surname(str(item.get("witness") or item.get("witness_name") or ""))
        if not w:
            continue
        raw_page = item.get("page") or item.get("us_page") or item.get("page_num")
        if raw_page is None:
            continue
        m = re.search(r"(\d+)", str(raw_page))
        if not m:
            continue
        pno = int(m.group(1))
        if not (1 <= pno <= 1152):
            continue
        topic_label = str(item.get("topic") or item.get("dispute") or "general").strip().lower()
        quote = str(item.get("quote") or "").strip()
        v_ok = True
        if bundle is not None and quote:
            quotes_checked += 1
            chk = verify_claim_verbatim(
                bundle,
                inquiry="US",
                page_num=pno,
                quote=quote,
                measured_total_tokens=measured_total_tokens,
                witness_name=w,
                min_words=4,  # Digest short excerpts can be 4..40 words
                max_words=40,
                page_tolerance=page_tolerance,
            )
            v_ok = chk.verified
            if v_ok:
                quotes_verified += 1
        elif bundle is not None and require_verbatim and not quote:
            v_ok = False
        parsed.append({"witness": w, "page": pno, "topic": topic_label, "verified": v_ok})

    # Map each verified predicted item to matching GT pairs (±page_tolerance)
    cluster_gt_topics: dict[str, dict[str, set[str]]] = {}  # pred_topic -> {gt_topic: {witnesses}}
    item_matches: list[tuple[dict[str, Any], list[tuple[str, int]]]] = []

    for row in parsed:
        if require_verbatim and not row["verified"]:
            item_matches.append((row, []))
            continue
        matched: list[tuple[str, int]] = []
        for delta in range(-page_tolerance, page_tolerance + 1):
            cand = (row["witness"], row["page"] + delta)
            if cand in gt_pairs:
                matched.append(cand)
        item_matches.append((row, matched))
        for cand in matched:
            for gt_top in gt_pair_to_topics.get(cand, set()):
                cluster_gt_topics.setdefault(row["topic"], {}).setdefault(gt_top, set()).add(row["witness"])

    # Credit pairs (both raw verified recall and multi-witness cluster-verified recall)
    raw_matched_gt: set[tuple[str, int]] = set()
    cluster_matched_gt: set[tuple[str, int]] = set()
    pred_pairs_all = {(r["witness"], r["page"]) for r in parsed}
    pred_pairs_hit_raw: set[tuple[str, int]] = set()
    pred_pairs_hit_cluster: set[tuple[str, int]] = set()
    topics_hit: set[str] = set()

    for row, matched in item_matches:
        if not matched:
            continue
        pred_key = (row["witness"], row["page"])
        pred_pairs_hit_raw.add(pred_key)
        for cand in matched:
            raw_matched_gt.add(cand)
            cand_topics = gt_pair_to_topics.get(cand, set())
            multi_ok = any(
                len(cluster_gt_topics.get(row["topic"], {}).get(gt_top, set())) >= 2
                for gt_top in cand_topics
            )
            if (not require_multi_witness_cluster) or multi_ok:
                cluster_matched_gt.add(cand)
                pred_pairs_hit_cluster.add(pred_key)
                topics_hit.update(cand_topics)

    gt_n = max(1, len(gt_pairs))
    pred_n = max(1, len(pred_pairs_all))
    recall = len(cluster_matched_gt) / gt_n
    prec = len(pred_pairs_hit_cluster) / pred_n if pred_pairs_all else 0.0
    raw_recall = len(raw_matched_gt) / gt_n
    verbatim_pct = (quotes_verified / quotes_checked * 100.0) if quotes_checked > 0 else 0.0

    def _f1(r: float, p: float) -> float:
        return (2 * r * p / (r + p)) if (r + p) > 0 else 0.0

    return {
        "gt_pairs_count": len(gt_pairs),
        "predicted_pairs_count": len(pred_pairs_all),
        "quotes_checked": quotes_checked,
        "quotes_verified": quotes_verified,
        "verbatim_pct": round(verbatim_pct, 2),
        "raw_hits": len(raw_matched_gt),
        "raw_recall_pct": round(raw_recall * 100, 2),
        "cluster_hits": len(cluster_matched_gt),
        "recall_pct": round(recall * 100, 2),
        "precision_pct": round(prec * 100, 2),
        "f1_pct": round(_f1(recall, prec) * 100, 2),
        "gt_topics_covered": len(topics_hit),
    }
