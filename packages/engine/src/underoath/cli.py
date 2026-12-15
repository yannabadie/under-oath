"""CLI entrypoint for Under Oath (`underoath build-corpus | pilot | sweep | replay`)."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path
from typing import Any

from .arms import (
    CONTRADICTION_N_MAX,
    DIGEST_N_MAX,
    build_blind_digest_prompt,
    build_contradictions_prompt,
    run_arm_a_full,
    run_arm_g_tool_agent,
    run_arm_m_map_reduce,
    run_arm_r_hybrid_rag,
    run_arm_z_memory,
)
from .corpus import (
    DEFAULT_CACHE_DIR,
    CorpusBundle,
    build_titanic_corpus,
    load_generic_directory,
)
from .digest_gt import canonical_surname, load_digest_gt, score_digest_reconstruction
from .findings_builder import build_findings_document, write_findings_atomic
from .phase2_sweep import run_phase2_sweep
from .savant_client import BudgetTracker, SavantClient, SavantResult
from .verifier import verify_claim_verbatim


def _verify_contradictions_list(
    bundle: CorpusBundle,
    raw_items: list[dict[str, Any]],
    measured_tokens: int,
    *,
    snap_client: SavantClient | None = None,
    short_arm_pairs: set[tuple[str, str]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    verified_out: list[dict[str, Any]] = []
    claims_checked = 0
    claims_verified = 0
    seen_pairs: set[tuple[str, str, int, int]] = set()

    for idx, item in enumerate(raw_items):
        ca = item.get("claim_a") or {}
        cb = item.get("claim_b") or {}
        if not isinstance(ca, dict) or not isinstance(cb, dict):
            continue
        inq_a = str(ca.get("inquiry", "US")).upper()
        inq_b = str(cb.get("inquiry", "US")).upper()
        try:
            page_a = int(str(ca.get("page", "")).replace("US", "").replace("UK", "").replace("p.", "").strip().split()[0])
            page_b = int(str(cb.get("page", "")).replace("US", "").replace("UK", "").replace("p.", "").strip().split()[0])
        except (ValueError, IndexError):
            continue

        quote_a = str(ca.get("quote", "")).strip()
        quote_b = str(cb.get("quote", "")).strip()
        w_a = str(ca.get("witness_name") or ca.get("witness") or "").strip()
        w_b = str(cb.get("witness_name") or cb.get("witness") or "").strip()
        if not quote_a or not quote_b or not w_a or not w_b:
            continue

        claims_checked += 2
        chk_a = verify_claim_verbatim(
            bundle, inquiry=inq_a, page_num=page_a, quote=quote_a,
            measured_total_tokens=measured_tokens, witness_name=w_a,
        )
        chk_b = verify_claim_verbatim(
            bundle, inquiry=inq_b, page_num=page_b, quote=quote_b,
            measured_total_tokens=measured_tokens, witness_name=w_b,
        )
        if chk_a.verified:
            claims_verified += 1
        if chk_b.verified:
            claims_verified += 1

        both_ok = chk_a.verified and chk_b.verified
        if not both_ok:
            continue

        s_a = canonical_surname(w_a)
        s_b = canonical_surname(w_b)
        if not s_a or not s_b or s_a == s_b:
            continue
        dedup_key = tuple(sorted([(s_a, chk_a.matched_page or page_a), (s_b, chk_b.matched_page or page_b)]))
        flat_key = (dedup_key[0][0], dedup_key[1][0], dedup_key[0][1], dedup_key[1][1])
        if flat_key in seen_pairs:
            continue
        seen_pairs.add(flat_key)

        tok_dist = abs(chk_a.token_offset - chk_b.token_offset)
        outside_128k = tok_dist > 128_000
        pair_surnames = tuple(sorted([s_a, s_b]))
        missed_by_short = (
            short_arm_pairs is not None and pair_surnames not in short_arm_pairs
        )

        snap_info = {"same_event": 0.9, "temporal_shift": 0.1, "verdict": "direct_contradiction"}
        if snap_client is not None:
            snap_raw = snap_client.snap_triage_contradiction(
                topic=str(item.get("topic") or item.get("headline") or "Dispute"),
                claim_a_desc=f"{w_a} ({inq_a} p.{chk_a.matched_page}): \"{quote_a}\"",
                claim_b_desc=f"{w_b} ({inq_b} p.{chk_b.matched_page}): \"{quote_b}\"",
                context_note=str(item.get("context_note") or ""),
            )
            snap_info = {
                "same_event": snap_raw["same_event"],
                "temporal_shift": snap_raw["temporal_shift"],
                "verdict": snap_raw["verdict"],
            }

        if snap_info["temporal_shift"] >= 0.50 or snap_info["verdict"] == "temporal_shift":
            rel_type = "temporal_shift"
        elif (
            snap_info["same_event"] >= 0.80
            and snap_info["temporal_shift"] <= 0.25
            and snap_info["verdict"] == "direct_contradiction"
        ):
            rel_type = "direct_contradiction"
        else:
            rel_type = "partial_discrepancy"

        verified_out.append(
            {
                "id": str(item.get("id") or f"clash-{idx+1:02d}-{s_a}-{s_b}"),
                "topic": str(item.get("topic") or "Sworn Testimony Dispute"),
                "headline": str(item.get("headline") or f"{w_a} vs. {w_b}"),
                "relation_type": rel_type,
                "verified_verbatim": True,
                "token_distance": tok_dist,
                "outside_128k": outside_128k,
                "missed_by_short_arms": missed_by_short,
                "claim_a": {
                    "witness_id": f"{inq_a.lower()}-{s_a}",
                    "witness_name": w_a,
                    "inquiry": inq_a,
                    "page": f"{inq_a} p.{chk_a.matched_page}",
                    "quote": quote_a,
                    "token_offset": chk_a.token_offset,
                    "source_url": chk_a.source_url,
                    "scan_url": chk_a.scan_url,
                },
                "claim_b": {
                    "witness_id": f"{inq_b.lower()}-{s_b}",
                    "witness_name": w_b,
                    "inquiry": inq_b,
                    "page": f"{inq_b} p.{chk_b.matched_page}",
                    "quote": quote_b,
                    "token_offset": chk_b.token_offset,
                    "source_url": chk_b.source_url,
                    "scan_url": chk_b.scan_url,
                },
                "snap_triage": snap_info,
            }
        )

    stats = {
        "claims_checked": claims_checked,
        "claims_verified": claims_verified,
        "verbatim_pct": round((claims_verified / claims_checked * 100.0), 2) if claims_checked else 0.0,
        "verified_pairs_total": len(verified_out),
        "direct_contradictions": sum(1 for x in verified_out if x["relation_type"] == "direct_contradiction"),
        "direct_outside_128k": sum(
            1 for x in verified_out
            if x["relation_type"] == "direct_contradiction" and x["outside_128k"]
        ),
        "direct_outside_128k_missed_by_short": sum(
            1 for x in verified_out
            if x["relation_type"] == "direct_contradiction"
            and x["outside_128k"]
            and x["missed_by_short_arms"]
        ),
        "temporal_shifts_filtered": sum(1 for x in verified_out if x["relation_type"] == "temporal_shift"),
    }
    return verified_out, stats


def _extract_surname_pairs(raw_items: list[dict[str, Any]]) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for it in raw_items:
        ca = it.get("claim_a") or {}
        cb = it.get("claim_b") or {}
        sa = canonical_surname(str(ca.get("witness_name") or ca.get("witness") or ""))
        sb = canonical_surname(str(cb.get("witness_name") or cb.get("witness") or ""))
        if sa and sb and sa != sb:
            pairs.add(tuple(sorted([sa, sb])))
    return pairs


def cmd_build_corpus(args: argparse.Namespace) -> int:
    cache_dir = Path(args.cache_dir)
    bundle = build_titanic_corpus(cache_dir=cache_dir, force=args.force)
    entries, pairs = load_digest_gt(cache_dir)
    print(json.dumps({
        "corpus": bundle.metadata,
        "digest_gt": {
            "entries": len(entries),
            "unique_witness_page_pairs": len(pairs),
            "topics": len({e.topic for e in entries}),
        },
    }, indent=2))
    return 0


def cmd_pilot(args: argparse.Namespace) -> int:
    cache_dir = Path(args.cache_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    receipts_path = out_dir / "pilot_receipts.jsonl"

    bundle = build_titanic_corpus(cache_dir=cache_dir)
    gt_entries, _ = load_digest_gt(cache_dir)

    budget = BudgetTracker(max_budget_usd=args.max_budget_usd, receipts_path=receipts_path)
    client = SavantClient(budget=budget)

    digest_prompt = build_blind_digest_prompt(DIGEST_N_MAX)
    clash_prompt = build_contradictions_prompt(CONTRADICTION_N_MAX)
    cache_key = f"under-oath-pilot-{bundle.metadata['prefix_sha256'][:12]}"

    def _save_partial(arm_id: str, d_json: dict[str, Any], c_json: dict[str, Any]) -> None:
        (out_dir / f"pilot_partial_{arm_id}.json").write_text(
            json.dumps({"digest": d_json, "clashes": c_json}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    # 1. Full Record (1 cold call Digest + 1 warm cached call Contradictions)
    print("[Pilot] Running Full Record (Blind Digest, cold prefix)...", flush=True)
    a_dig_json, a_dig_res = run_arm_a_full(
        client, bundle, task_id="pilot-digest-A", question=digest_prompt, cache_key=cache_key
    )
    measured_tokens = a_dig_res.prompt_tokens
    print(
        f"  -> Full Record Digest: prompt_tokens={measured_tokens:,}, cached={a_dig_res.cached_tokens:,}, "
        f"entries={len(a_dig_json.get('entries', []))}, time={a_dig_res.total_s}s, cost=${a_dig_res.cost_usd:.4f}",
        flush=True,
    )

    print("[Pilot] Running Full Record (Contradictions, warm cached prefix)...", flush=True)
    a_cla_json, a_cla_res = run_arm_a_full(
        client, bundle, task_id="pilot-clashes-A", question=clash_prompt, cache_key=cache_key
    )
    print(
        f"  -> Full Record Clashes: prompt_tokens={a_cla_res.prompt_tokens:,}, cached={a_cla_res.cached_tokens:,} "
        f"({a_cla_res.cache_hit_rate*100:.1f}%), clashes={len(a_cla_json.get('contradictions', []))}, "
        f"time={a_cla_res.total_s}s, cost=${a_cla_res.cost_usd:.4f}",
        flush=True,
    )
    _save_partial("A", a_dig_json, a_cla_json)
    a_dig_preview = score_digest_reconstruction(
        a_dig_json.get("entries", []), gt_entries, bundle=bundle, measured_total_tokens=measured_tokens
    )
    _, a_cla_preview = _verify_contradictions_list(
        bundle, a_cla_json.get("contradictions", []), measured_tokens, snap_client=None
    )
    print(
        f"  -> Full Record PREVIEW: digest_recall={a_dig_preview['recall_pct']}% (raw={a_dig_preview['raw_recall_pct']}%, "
        f"verb={a_dig_preview['verbatim_pct']}%) | clashes_verb={a_cla_preview['verbatim_pct']}% "
        f"({a_cla_preview['verified_pairs_total']} pairs, {a_cla_preview['direct_outside_128k']} >128k)",
        flush=True,
    )

    # 2. No Corpus (Memory Control — 0 tokens)
    print("[Pilot] Running No Corpus (Memory Control)...", flush=True)
    z_dig_json, z_dig_res = run_arm_z_memory(client, task_id="pilot-digest-Z", question=digest_prompt)
    z_cla_json, z_cla_res = run_arm_z_memory(client, task_id="pilot-clashes-Z", question=clash_prompt)
    print(
        f"  -> No Corpus done: entries={len(z_dig_json.get('entries', []))}, "
        f"clashes={len(z_cla_json.get('contradictions', []))}, spent=${budget.spent_usd:.4f}",
        flush=True,
    )
    _save_partial("Z", z_dig_json, z_cla_json)

    # 3. 128k + Search (128k Hybrid RAG)
    print("[Pilot] Running 128k + Search (128k Hybrid RAG)...", flush=True)
    r_dig_json, r_dig_res = run_arm_r_hybrid_rag(
        client, bundle, task_id="pilot-digest-R", question=digest_prompt, inquiry_filter="US"
    )
    r_cla_json, r_cla_res = run_arm_r_hybrid_rag(
        client, bundle, task_id="pilot-clashes-R", question=clash_prompt, inquiry_filter=None
    )
    print(
        f"  -> 128k + Search done: entries={len(r_dig_json.get('entries', []))}, "
        f"clashes={len(r_cla_json.get('contradictions', []))}, spent=${budget.spent_usd:.4f}",
        flush=True,
    )
    _save_partial("R", r_dig_json, r_cla_json)

    # 4. 128k Agent (20 turns)
    print("[Pilot] Running 128k Agent (20 turns)...", flush=True)
    g_dig_json, g_dig_res = run_arm_g_tool_agent(
        client, bundle, task_id="pilot-digest-G", question=digest_prompt, max_turns=20, inquiry_scope="US"
    )
    g_cla_json, g_cla_res = run_arm_g_tool_agent(
        client, bundle, task_id="pilot-clashes-G", question=clash_prompt, max_turns=20, inquiry_scope="ALL"
    )
    print(
        f"  -> 128k Agent done: turns={len(g_dig_res)}+{len(g_cla_res)}, entries={len(g_dig_json.get('entries', []))}, "
        f"clashes={len(g_cla_json.get('contradictions', []))}, spent=${budget.spent_usd:.4f}",
        flush=True,
    )
    _save_partial("G", g_dig_json, g_cla_json)

    # 5. 64k Map-Reduce
    print("[Pilot] Running 64k Map-Reduce...", flush=True)
    m_dig_json, m_dig_res = run_arm_m_map_reduce(
        client, bundle, task_id="pilot-digest-M", question=digest_prompt, inquiry_filter="US"
    )
    m_cla_json, m_cla_res = run_arm_m_map_reduce(
        client, bundle, task_id="pilot-clashes-M", question=clash_prompt, inquiry_filter=None
    )
    print(
        f"  -> 64k Map-Reduce done: calls={len(m_dig_res)}+{len(m_cla_res)}, entries={len(m_dig_json.get('entries', []))}, "
        f"clashes={len(m_cla_json.get('contradictions', []))}, spent=${budget.spent_usd:.4f}",
        flush=True,
    )
    _save_partial("M", m_dig_json, m_cla_json)

    # Save raw arm outputs for deterministic offline replay
    raw_outputs = {
        "measured_prompt_tokens": measured_tokens,
        "A": {"digest": a_dig_json, "clashes": a_cla_json},
        "R": {"digest": r_dig_json, "clashes": r_cla_json},
        "G": {"digest": g_dig_json, "clashes": g_cla_json},
        "M": {"digest": m_dig_json, "clashes": m_cla_json},
        "Z": {"digest": z_dig_json, "clashes": z_cla_json},
    }
    (out_dir / "pilot_raw_outputs.json").write_text(
        json.dumps(raw_outputs, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Deterministic scoring across all 5 arms
    def _agg(res_list: list[SavantResult]) -> tuple[int, float, float]:
        calls = len(res_list)
        med_s = round(statistics.median(r.total_s for r in res_list), 2) if res_list else 0.0
        cost = round(sum(r.cost_usd for r in res_list), 4)
        return calls, med_s, cost

    z_and_g_pairs = _extract_surname_pairs(z_cla_json.get("contradictions", [])) | _extract_surname_pairs(
        g_cla_json.get("contradictions", [])
    )

    print("[Pilot] Verifying verbatim quotes & running SubQ Snap 1.3 triage...", flush=True)
    verified_a_clashes, a_clash_stats = _verify_contradictions_list(
        bundle,
        a_cla_json.get("contradictions", []),
        measured_tokens,
        snap_client=client,
        short_arm_pairs=z_and_g_pairs,
    )

    arm_scores: dict[str, Any] = {}
    benchmark_arms_out: list[dict[str, Any]] = []
    arm_meta = [
        ("A", "Full Record (1 Call)", f"{measured_tokens/1_000_000:.2f}M tokens", a_dig_json, a_cla_json, [a_dig_res]),
        ("G", "128k Tool Agent", "128k + grep/read", g_dig_json, g_cla_json, g_dig_res),
        ("R", "128k Hybrid RAG", "128k + BM25/vec", r_dig_json, r_cla_json, [r_dig_res]),
        ("M", "64k Map-Reduce", "64k chunked", m_dig_json, m_cla_json, m_dig_res),
        ("Z", "No Corpus (Memory)", "0 tokens", z_dig_json, z_cla_json, [z_dig_res]),
    ]

    for aid, label, win_lbl, d_json, c_json, d_res_list in arm_meta:
        d_score = score_digest_reconstruction(
            d_json.get("entries", []),
            gt_entries,
            bundle=bundle,
            measured_total_tokens=measured_tokens,
        )
        if aid == "A":
            c_stats = a_clash_stats
        else:
            _, c_stats = _verify_contradictions_list(
                bundle, c_json.get("contradictions", []), measured_tokens, snap_client=None
            )
        calls, med_s, cost = _agg(d_res_list)
        arm_scores[aid] = {"digest": d_score, "clashes": c_stats, "calls": calls, "median_s": med_s, "cost_usd": cost}
        benchmark_arms_out.append(
            {
                "id": aid,
                "label": label,
                "window_label": win_lbl,
                "recall_pct": d_score["recall_pct"],
                "precision_pct": d_score["precision_pct"],
                "verified_clashes": c_stats["direct_contradictions"],
                "calls": calls,
                "median_s": med_s,
                "cost_usd": cost,
            }
        )

    best_short_recall = max(arm_scores[k]["digest"]["recall_pct"] for k in ("R", "G", "M", "Z"))
    a_recall = arm_scores["A"]["digest"]["recall_pct"]
    margin_pts = round(a_recall - best_short_recall, 2)

    gate_checks = {
        "prompt_tokens_ge_2m": measured_tokens >= 2_000_000,
        "verbatim_ge_90pct": a_clash_stats["verbatim_pct"] >= 90.0,
        "digest_margin_ge_20pts": margin_pts >= 20.0,
        "long_tail_clashes_ge_10": a_clash_stats["direct_outside_128k_missed_by_short"] >= 10,
        "all_5_arms_executed": all(arm_scores[k]["calls"] >= 1 for k in ("A", "R", "G", "M", "Z")),
    }
    summary = {
        "measured_prompt_tokens": measured_tokens,
        "warm_cache_hit_pct": round(a_cla_res.cache_hit_rate * 100.0, 2),
        "cold_latency_s": a_dig_res.total_s,
        "warm_latency_s": a_cla_res.total_s,
        "warm_cost_usd": a_cla_res.cost_usd,
        "total_pilot_spend_usd": round(budget.spent_usd, 4),
        "arm_a_digest_recall_pct": a_recall,
        "best_short_arm_recall_pct": best_short_recall,
        "digest_margin_pts": margin_pts,
        "arm_a_clash_stats": a_clash_stats,
        "arms": arm_scores,
        "gate_checks": gate_checks,
        "gate_pass": all(gate_checks.values()),
    }
    (out_dir / "pilot_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Write pilot findings.json if requested
    if args.findings_out:
        doc = build_findings_document(
            bundle=bundle,
            measured_tokens=measured_tokens,
            cold_latency_s=a_dig_res.total_s,
            warm_latency_s=a_cla_res.total_s,
            warm_cost_usd=a_cla_res.cost_usd,
            cache_hit_pct=a_cla_res.cache_hit_rate * 100.0,
            contradictions=verified_a_clashes,
            benchmark_arms=benchmark_arms_out,
        )
        write_findings_atomic(doc, Path(args.findings_out))

    print(json.dumps(summary, indent=2))
    return 0


def cmd_sweep(args: argparse.Namespace) -> int:
    """Generalist CLI: `underoath sweep ./transcripts/` on any testimony folder."""
    target = Path(args.directory)
    bundle = load_generic_directory(target)
    budget = BudgetTracker(max_budget_usd=args.max_budget_usd)
    client = SavantClient(budget=budget)
    prompt = build_contradictions_prompt(args.max_findings)
    cache_key = f"under-oath-sweep-{bundle.metadata['prefix_sha256'][:12]}"
    raw_json, res = run_arm_a_full(
        client, bundle, task_id="generic-sweep", question=prompt, cache_key=cache_key
    )
    out = {
        "corpus": bundle.metadata,
        "usage": {
            "prompt_tokens": res.prompt_tokens,
            "cached_tokens": res.cached_tokens,
            "total_s": res.total_s,
            "cost_usd": res.cost_usd,
        },
        "contradictions": raw_json.get("contradictions", []),
    }
    if args.out:
        Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def cmd_phase2(args: argparse.Namespace) -> int:
    summary = run_phase2_sweep(
        cache_dir=Path(args.cache_dir),
        receipts_dir=Path(args.out_dir),
        findings_out=Path(args.findings_out),
        max_budget_usd=args.max_budget_usd,
    )
    print(json.dumps(summary, indent=2))
    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    """Offline zero-API-key deterministic verification of SHA256SUMS, receipts & findings.json."""
    receipts_dir = Path(args.receipts_dir)
    findings_path = Path(args.findings)
    if not findings_path.exists():
        print(f"Missing findings file: {findings_path}", file=sys.stderr)
        return 1
    data = json.loads(findings_path.read_text(encoding="utf-8"))
    clashes = data.get("contradictions", [])
    unverified = [c["id"] for c in clashes if not c.get("verified_verbatim")]
    lifeboats = data.get("lifeboats", [])

    sha_mismatches: list[str] = []
    sha_checked = 0
    sums_file = receipts_dir / "SHA256SUMS.txt"
    if sums_file.exists():
        # Locate repo root containing receipts_dir
        cur = receipts_dir.resolve().parent
        for line in sums_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            expected_hash, rel_path = line.split(None, 1)
            target = (cur / rel_path.strip())
            if not target.exists():
                sha_mismatches.append(f"missing:{rel_path}")
                continue
            actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()
            sha_checked += 1
            if actual_hash != expected_hash:
                sha_mismatches.append(f"mismatch:{rel_path}")

    ok = (not unverified) and (not sha_mismatches) and (len(lifeboats) == 20)
    print(json.dumps({
        "status": "PASS" if ok else "FAIL",
        "findings_sha256": hashlib.sha256(findings_path.read_bytes()).hexdigest(),
        "corpus_tokens_measured": data.get("meta", {}).get("corpus_tokens_measured", 0),
        "verified_findings_total": len(clashes),
        "direct_contradictions": sum(1 for c in clashes if c.get("relation_type") == "direct_contradiction"),
        "direct_outside_128k": sum(
            1 for c in clashes
            if c.get("relation_type") == "direct_contradiction" and c.get("outside_128k")
        ),
        "temporal_shifts": sum(1 for c in clashes if c.get("relation_type") == "temporal_shift"),
        "lifeboats_count": len(lifeboats),
        "unverified_count": len(unverified),
        "sha256sums_checked": sha_checked,
        "sha256sums_mismatches": sha_mismatches,
    }, indent=2))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="underoath", description="Under Oath 4M Cross-Examination Engine")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build-corpus", help="Download, verify SHA-256, and extract Titanic 1912 corpus")
    p_build.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR))
    p_build.add_argument("--force", action="store_true")
    p_build.set_defaults(func=cmd_build_corpus)

    p_pilot = sub.add_parser("pilot", help="Run symmetric 5-arm benchmark pilot with Snap 1.3 triage")
    p_pilot.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR))
    p_pilot.add_argument("--out-dir", default="receipts")
    p_pilot.add_argument("--findings-out", default="apps/web/public/data/findings.json")
    p_pilot.add_argument("--max-budget-usd", type=float, default=3.50)
    p_pilot.set_defaults(func=cmd_pilot)

    p_sweep = sub.add_parser("sweep", help="Cross-examine any local directory of sworn transcripts")
    p_sweep.add_argument("directory")
    p_sweep.add_argument("--out", default="")
    p_sweep.add_argument("--max-findings", type=int, default=25)
    p_sweep.add_argument("--max-budget-usd", type=float, default=2.00)
    p_sweep.set_defaults(func=cmd_sweep)

    p_phase2 = sub.add_parser("phase2", help="Run targeted warm-cache full sweep and freeze findings.json")
    p_phase2.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR))
    p_phase2.add_argument("--out-dir", default="receipts")
    p_phase2.add_argument("--findings-out", default="apps/web/public/data/findings.json")
    p_phase2.add_argument("--max-budget-usd", type=float, default=2.50)
    p_phase2.set_defaults(func=cmd_phase2)

    p_replay = sub.add_parser("replay", help="Offline zero-key verification of receipts and findings.json")
    p_replay.add_argument("--receipts-dir", default="receipts")
    p_replay.add_argument("--findings", default="apps/web/public/data/findings.json")
    p_replay.set_defaults(func=cmd_replay)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
