"""Builds and atomically writes `apps/web/public/data/findings.json` matching the shared contract."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .corpus import CorpusBundle

# Canonical coordinates of the 20 Titanic lifeboats (1..16, A..D) on top-down deck view
LIFEBOAT_DECK_COORDS: dict[str, dict[str, Any]] = {
    "1": {"label": "Emergency Boat 1", "side": "starboard", "x_pct": 17, "y_pct": 22},
    "2": {"label": "Emergency Boat 2", "side": "port", "x_pct": 17, "y_pct": 78},
    "3": {"label": "Lifeboat 3", "side": "starboard", "x_pct": 28, "y_pct": 20},
    "4": {"label": "Lifeboat 4", "side": "port", "x_pct": 28, "y_pct": 80},
    "5": {"label": "Lifeboat 5", "side": "starboard", "x_pct": 34, "y_pct": 20},
    "6": {"label": "Lifeboat 6", "side": "port", "x_pct": 34, "y_pct": 80},
    "7": {"label": "Lifeboat 7", "side": "starboard", "x_pct": 40, "y_pct": 20},
    "8": {"label": "Lifeboat 8", "side": "port", "x_pct": 40, "y_pct": 80},
    "9": {"label": "Lifeboat 9", "side": "starboard", "x_pct": 60, "y_pct": 20},
    "10": {"label": "Lifeboat 10", "side": "port", "x_pct": 60, "y_pct": 80},
    "11": {"label": "Lifeboat 11", "side": "starboard", "x_pct": 66, "y_pct": 20},
    "12": {"label": "Lifeboat 12", "side": "port", "x_pct": 66, "y_pct": 80},
    "13": {"label": "Lifeboat 13", "side": "starboard", "x_pct": 72, "y_pct": 20},
    "14": {"label": "Lifeboat 14", "side": "port", "x_pct": 72, "y_pct": 80},
    "15": {"label": "Lifeboat 15", "side": "starboard", "x_pct": 78, "y_pct": 20},
    "16": {"label": "Lifeboat 16", "side": "port", "x_pct": 78, "y_pct": 80},
    "A": {"label": "Collapsible A", "side": "starboard", "x_pct": 22, "y_pct": 30},
    "B": {"label": "Collapsible B", "side": "port", "x_pct": 22, "y_pct": 70},
    "C": {"label": "Collapsible C", "side": "starboard", "x_pct": 22, "y_pct": 22},
    "D": {"label": "Collapsible D", "side": "port", "x_pct": 22, "y_pct": 78},
}

# Official British Inquiry Final Report (Senate Doc 933 p. 51) printed lifeboat counts
UK_REPORT_BOAT_COUNTS: dict[str, str] = {
    "1": "12", "2": "18", "3": "32", "4": "40", "5": "41", "6": "28", "7": "28", "8": "28",
    "9": "56", "10": "55", "11": "70", "12": "40", "13": "64", "14": "60", "15": "70", "16": "50",
    "A": "13", "B": "30", "C": "71", "D": "44",
}


def build_findings_document(
    *,
    bundle: CorpusBundle,
    measured_tokens: int,
    cold_latency_s: float,
    warm_latency_s: float,
    warm_cost_usd: float,
    cache_hit_pct: float,
    contradictions: list[dict[str, Any]],
    benchmark_arms: list[dict[str, Any]],
    lifeboats_override: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble the canonical `findings.json` payload matching the Web App + Remotion schema."""
    witnesses_out = [
        {
            "id": w.id,
            "name": w.name,
            "role": w.role or "Sworn Witness",
            "inquiry": w.inquiry,
            "page_start": w.page_start,
            "page_end": w.page_end,
            "token_start": bundle.char_to_token(w.char_start, measured_tokens),
            "token_end": bundle.char_to_token(w.char_end, measured_tokens),
        }
        for w in bundle.witnesses
    ]

    direct_verified = [
        c for c in contradictions
        if c.get("verified_verbatim") and c.get("relation_type") == "direct_contradiction"
    ]
    outside_128k = [c for c in direct_verified if c.get("outside_128k")]

    if lifeboats_override is not None:
        lifeboats = lifeboats_override
    else:
        lifeboats = []
        for bid, meta in LIFEBOAT_DECK_COORDS.items():
            linked_ids = [
                c["id"] for c in contradictions
                if f"boat-{bid.lower()}" in c.get("id", "").lower()
                or f"collapsible {bid.lower()}" in c.get("topic", "").lower()
                or f"boat {bid.lower()}" in c.get("topic", "").lower()
            ]
            status = "consistent"
            if any(
                c["id"] in linked_ids and c.get("relation_type") == "direct_contradiction"
                for c in contradictions
            ):
                status = "direct_contradiction"
            elif any(
                c["id"] in linked_ids and c.get("relation_type") == "temporal_shift"
                for c in contradictions
            ):
                status = "temporal_shift"
            lifeboats.append(
                {
                    "id": bid,
                    "label": meta["label"],
                    "side": meta["side"],
                    "x_pct": meta["x_pct"],
                    "y_pct": meta["y_pct"],
                    "reported_counts": [],
                    "official_report_count": UK_REPORT_BOAT_COUNTS.get(bid, ""),
                    "status": status,
                    "transfers_to": ["12"] if bid == "14" else [],
                    "contradiction_ids": linked_ids,
                }
            )

    return {
        "meta": {
            "project": "Under Oath",
            "mode": "recorded_verified",
            "corpus_tokens_measured": measured_tokens,
            "pages_count": len(bundle.pages),
            "witnesses_count": len(witnesses_out),
            "cold_latency_s": round(cold_latency_s, 2),
            "warm_latency_s": round(warm_latency_s, 2),
            "warm_cost_usd": round(warm_cost_usd, 4),
            "cache_hit_pct": round(cache_hit_pct, 2),
            "verified_contradictions_count": len(direct_verified),
            "outside_128k_count": len(outside_128k),
        },
        "witnesses": witnesses_out,
        "contradictions": contradictions,
        "lifeboats": lifeboats,
        "benchmark": {
            "task": "Rebuilding the held-out 1912 Senate Official Digest (no topic hints)",
            "same_model": "subq-savant-1.4",
            "arms": benchmark_arms,
        },
    }


def write_findings_atomic(payload: dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, out_path)
    return out_path
