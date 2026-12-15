"""Deterministic anti-leakage, verbatim verification, and Digest scoring tests.

Must pass 100% BEFORE any live API benchmark call is executed.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from underoath.corpus import DEFAULT_CACHE_DIR, build_titanic_corpus
from underoath.digest_gt import load_digest_gt, score_digest_reconstruction
from underoath.verifier import verify_claim_verbatim

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def titanic_bundle():
    if not (DEFAULT_CACHE_DIR / "USInq.pdf").exists():
        pytest.skip("Local Titanic PDFs not present in cache dir")
    return build_titanic_corpus(DEFAULT_CACHE_DIR)


def test_leakage_no_us_digest_in_clean_corpus(titanic_bundle):
    """Verify the 1912 US Senate Digest of Testimony is strictly absent from corpus_clean."""
    text = titanic_bundle.prefix_text
    assert "DIGEST OF TESTIMONY" not in text
    assert "Page 1153" not in text

    # Check >= 10 exact canary strings pulled from the held-out 1912 Digest
    digest_canaries = [
        "COLLISION, EFFECT OF:",
        "DISTINCTION BETWEEN PASSENGERS:",
        "LOOKOUT MEN, GLASSES FOR:",
        "SHIP SINKING, EXPLOSIONS:",
        "WOMEN NOT ON HAND FOR LOADING:",
        "BOATS IN DETAIL:",
        "BOATS GENERAL:",
        "DISTRESS SIGNALS FIRED:",
        "WATER ADMITTED TO SHIP:",
        "DRILL OR BOAT STATIONS:",
        '"No alarm sounded." Maj. Peuchen',
        '"Broke in halves," Seaman Osman',
    ]
    for canary in digest_canaries:
        assert canary not in text, f"Held-out Digest canary leaked into corpus_clean: {canary!r}"


def test_leakage_no_uk_speeches_or_final_report(titanic_bundle):
    """Verify British closing speeches and UK Final Report are strictly excluded."""
    text = titanic_bundle.prefix_text
    uk_pages = [p for p in titanic_bundle.pages if p.inquiry == "UK"]
    assert uk_pages[0].page_num == 7
    assert uk_pages[-1].page_num == 1783
    assert "Mr. Scanlan: My Lord, at the outset, as this is the first opportunity" not in text
    assert "losssteamshipti00titgoog" not in text
    assert "Senate Doc 933" not in text


def test_leakage_no_modern_editorial_notes_or_urls(titanic_bundle):
    """Verify zero modern editorial URLs or copyright headers appear in corpus_clean."""
    text = titanic_bundle.prefix_text
    for forbidden in ("Titanic Inquiry Project", "titanicinquiry.org", "Copyright ©", "http://", "https://"):
        assert forbidden.lower() not in text.lower(), f"Forbidden modern marker found: {forbidden!r}"


def test_git_tree_contains_no_pdf_or_full_transcripts():
    """Verify zero PDFs or full-text inquiry dumps are tracked in Git."""
    res = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = res.stdout.splitlines()
    for path in tracked:
        low = path.lower()
        assert not low.endswith(".pdf"), f"PDF tracked in git: {path}"
        assert "corpus_prefix.txt" not in low, f"Full corpus text tracked in git: {path}"
        assert "usinq.txt" not in low and "britishinquiry.txt" not in low


def test_verbatim_verifier_matches_historical_anchors(titanic_bundle):
    """Spot-check verbatim verification on genuine 1912 quotes at exact anchors."""
    chk_bright = verify_claim_verbatim(
        titanic_bundle,
        inquiry="US",
        page_num=839,
        quote="She broke in two. All at once she seemed to go up on end",
        measured_total_tokens=2_100_000,
        witness_name="Arthur Bright",
    )
    assert chk_bright.verified is True
    assert chk_bright.exact_page is True
    assert chk_bright.witness_confirmed is True

    chk_pearcey = verify_claim_verbatim(
        titanic_bundle,
        inquiry="UK",
        page_num=555,
        quote="Sixty-six passengers and five of the crew",
        measured_total_tokens=2_100_000,
        witness_name="Pearcey",
    )
    assert chk_pearcey.verified is True

    # Must reject fabricated quote
    chk_fake = verify_claim_verbatim(
        titanic_bundle,
        inquiry="US",
        page_num=69,
        quote="This sentence was completely fabricated and never occurred in 1912",
        measured_total_tokens=2_100_000,
        witness_name="Lightoller",
    )
    assert chk_fake.verified is False


def test_digest_scorer_enforces_verbatim_and_multi_witness_cluster(titanic_bundle):
    """Verify Digest scorer rejects guessed page numbers and single-witness clusters."""
    entries, pairs = load_digest_gt(DEFAULT_CACHE_DIR)
    assert len(entries) >= 400
    assert len(pairs) >= 350

    # Two genuine witnesses on SHIP SINKING with real verbatim quotes -> credited
    good_preds = [
        {
            "topic": "Hull Break-Up",
            "witness": "Arthur Bright",
            "page": 839,
            "quote": "She broke in two. All at once she seemed to go up on end",
        },
        {
            "topic": "Hull Break-Up",
            "witness": "Charles Lightoller",
            "page": 69,
            "quote": "Was the vessel broken in two in any manner, or intact? Mr. Lightoller. Absolutely intact.",
        },
    ]
    res_good = score_digest_reconstruction(
        good_preds, entries, bundle=titanic_bundle, measured_total_tokens=2_100_000
    )
    assert res_good["cluster_hits"] >= 2
    assert res_good["verbatim_pct"] == 100.0

    # Single-witness guessed page without verbatim quote -> 0 cluster hits
    bad_preds = [
        {"topic": "Solo Guess", "witness": "Arthur Bright", "page": 839, "quote": "fabricated non existent quote here"},
    ]
    res_bad = score_digest_reconstruction(
        bad_preds, entries, bundle=titanic_bundle, measured_total_tokens=2_100_000
    )
    assert res_bad["cluster_hits"] == 0
    assert res_bad["verbatim_pct"] == 0.0


def test_uk_question_index_resolves_flagship_anchors(titanic_bundle):
    """Verify inline British Inquiry Q.<M> numbers map deterministically to exact PDF pages."""
    assert titanic_bundle.resolve_uk_question_page(10417) == 555
    assert titanic_bundle.resolve_uk_question_page(17641) == 1004
    assert titanic_bundle.resolve_uk_question_page(14055) == 761


def test_frozen_findings_schema_and_verbatim_invariants():
    """Offline CI test validating frozen findings.json schema, counts, and hygiene."""
    import json

    findings_path = REPO_ROOT / "apps/web/public/data/findings.json"
    assert findings_path.exists(), "Frozen findings.json is missing"
    data = json.loads(findings_path.read_text(encoding="utf-8"))

    meta = data["meta"]
    assert meta["project"] == "Under Oath"
    assert meta["corpus_tokens_measured"] >= 2_000_000
    assert meta["cache_hit_pct"] >= 99.0

    contradictions = data["contradictions"]
    assert len(contradictions) >= 30
    valid_source_urls = {
        "https://www.titanicinquiry.org/USInq/AMInq01.php",
        "https://www.titanicinquiry.org/BOTInq/BOT01.php",
    }
    for item in contradictions:
        assert item["verified_verbatim"] is True
        for side in ("claim_a", "claim_b"):
            words = item[side]["quote"].split()
            assert 4 <= len(words) <= 45, f"Quote length out of range in {item['id']}.{side}"
            assert item[side]["source_url"] in valid_source_urls, (
                f"Invalid source_url in {item['id']}.{side}: {item[side]['source_url']}"
            )

    lifeboats = data["lifeboats"]
    assert len(lifeboats) == 20
    assert sum(1 for b in lifeboats if b.get("reported_counts")) == 20

    bench = data["benchmark"]
    assert bench.get("display_mode") == "long_range_tradeoff"
    assert isinstance(bench.get("tradeoff_note"), str) and "99.97% warm cache hit" in bench["tradeoff_note"]
    assert len(bench.get("arms", [])) == 5
    assert bench["arms"][0]["verified_clashes"] == 4

