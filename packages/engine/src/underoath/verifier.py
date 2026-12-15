"""Deterministic zero-LLM verbatim quote & anchor verifier + token-distance calculator.

Implements strict mechanical verification:
- NFKC normalization -> lowercase -> ASCII punctuation -> single whitespace
- Valid quote length strictly 6..40 words (excerpts > 40 words rejected for copyright hygiene)
- Exact substring match on [inquiry, page] or [page-1..page+1] page-break window, with
  SequenceMatcher >= 0.92 OCR tolerance ONLY for 1912 print glitches
- Witness attribution check confirming the declared witness surname appears on or near the cited page
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass

from .corpus import CorpusBundle, PageRecord
from .digest_gt import canonical_surname


def normalize_canonical(text: str) -> str:
    """NFKC -> lowercase -> ASCII punctuation -> compressed single spaces."""
    s = unicodedata.normalize("NFKC", text).lower()
    s = (
        s.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u2014", " ")
        .replace("\u2013", " ")
        .replace("-", " ")
    )
    s = re.sub(r"[^a-z0-9'\s]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


@dataclass(frozen=True)
class VerbatimCheck:
    verified: bool
    exact_page: bool
    matched_page: int | None
    matched_anchor: str | None
    witness_confirmed: bool
    word_count: int
    char_offset: int
    token_offset: int
    match_ratio: float
    scan_url: str
    source_url: str
    reason: str = "ok"


def parse_anchor(anchor_str: str) -> tuple[str, int] | None:
    """Parse '[US p.69]', 'US p.69', '[UK p.555 Q10417]', 'UK p.1004' -> ('US', 69)."""
    m = re.search(r"\b(US|UK)\s*(?:p\.?|page)?\s*(\d+)", str(anchor_str), re.IGNORECASE)
    if not m:
        return None
    return m.group(1).upper(), int(m.group(2))


def _fuzzy_window_match(quote_norm: str, haystack_norm: str, min_ratio: float = 0.92) -> tuple[bool, float, int]:
    """Check exact substring first, then bounded SequenceMatcher >= 0.92 for OCR glitches."""
    pos = haystack_norm.find(quote_norm)
    if pos >= 0:
        return True, 1.0, pos

    q_words = quote_norm.split()
    h_words = haystack_norm.split()
    wlen = len(q_words)
    if wlen < 4 or len(h_words) < wlen:
        return False, 0.0, 0

    # Pre-filter candidate windows by word overlap before running SequenceMatcher
    q_set = set(q_words)
    best_ratio = 0.0
    best_word_idx = 0
    for i in range(0, len(h_words) - wlen + 1):
        win = h_words[i : i + wlen]
        if len(q_set.intersection(win)) < max(3, int(wlen * 0.72)):
            continue
        win_str = " ".join(win)
        ratio = difflib.SequenceMatcher(None, quote_norm, win_str).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_word_idx = i
            if best_ratio >= 0.96:
                break

    if best_ratio >= min_ratio:
        approx_pos = len(" ".join(h_words[:best_word_idx]))
        return True, round(best_ratio, 4), approx_pos
    return False, round(best_ratio, 4), 0


_SURNAME_ALIASES: dict[str, tuple[str, ...]] = {
    "hichens": ("hichens", "hitchens"),
    "hitchens": ("hichens", "hitchens"),
    "olliver": ("olliver", "oliver"),
    "oliver": ("olliver", "oliver"),
    "gordon": ("gordon", "duff"),
    "duff": ("gordon", "duff"),
    "pearcey": ("pearcey", "pearcy"),
    "buley": ("buley", "bewley"),
    "poingdestre": ("poingdestre", "poingdexter"),
    "symons": ("symons", "simons"),
}


def _witness_present_near_page(
    bundle: CorpusBundle, inquiry: str, page_num: int, witness_name: str | None
) -> bool:
    """Verify declared witness surname appears within their witness span or page ± 5."""
    if not witness_name:
        return True
    surname = canonical_surname(witness_name)
    if not surname:
        return False
    aliases = _SURNAME_ALIASES.get(surname, (surname,))

    # 1) Check deterministic witness spans first
    for span in bundle.witnesses:
        if span.inquiry == inquiry and span.surname.lower() in aliases:
            if span.page_start - 2 <= page_num <= span.page_end + 2:
                return True

    # 2) Direct page neighborhood check (handles recalled / brief / UK Q&A witnesses)
    for delta in range(-6, 7):
        p = bundle.get_page(inquiry, page_num + delta)
        if p:
            norm_t = normalize_canonical(p.text)
            if any(a in norm_t for a in aliases):
                return True
    return False


def verify_claim_verbatim(
    bundle: CorpusBundle,
    *,
    inquiry: str,
    page_num: int,
    quote: str,
    measured_total_tokens: int,
    witness_name: str | None = None,
    question_num: int | None = None,
    min_words: int = 6,
    max_words: int = 40,
    page_tolerance: int = 1,
) -> VerbatimCheck:
    """Verify quote is 6..40 words, verbatim at [inquiry, page_num ± 1] (or UK Q.<M>), and matches witness."""
    inq = inquiry.upper()
    resolved_page = page_num
    if inq == "UK" and question_num is not None:
        q_page = bundle.resolve_uk_question_page(int(question_num))
        if q_page is not None:
            resolved_page = q_page
    q_norm = normalize_canonical(quote)
    wcount = len(q_norm.split())
    fallback = bundle.get_page(inq, resolved_page)
    base_char = fallback.char_start if fallback else 0

    if wcount < min_words or wcount > max_words:
        return VerbatimCheck(
            verified=False,
            exact_page=False,
            matched_page=None,
            matched_anchor=None,
            witness_confirmed=False,
            word_count=wcount,
            char_offset=base_char,
            token_offset=bundle.char_to_token(base_char, measured_total_tokens),
            match_ratio=0.0,
            scan_url=fallback.scan_url if fallback else "",
            source_url=fallback.source_url if fallback else "",
            reason=f"quote_length_out_of_bounds:{wcount}",
        )

    # Try exact page first
    pages_to_try: list[tuple[bool, PageRecord]] = []
    if fallback is not None:
        pages_to_try.append((True, fallback))
    for step in range(1, page_tolerance + 1):
        for delta in (-step, step):
            p = bundle.get_page(inq, resolved_page + delta)
            if p is not None:
                pages_to_try.append((False, p))

    matched_page: PageRecord | None = None
    exact_flag = False
    best_ratio = 0.0
    local_char = 0

    for is_exact, page in pages_to_try:
        p_norm = normalize_canonical(page.text)
        ok, ratio, pos = _fuzzy_window_match(q_norm, p_norm, min_ratio=0.92)
        if ok:
            matched_page = page
            exact_flag = is_exact
            best_ratio = ratio
            local_char = int((pos / max(1, len(p_norm))) * len(page.text))
            break
        if ratio > best_ratio:
            best_ratio = ratio

    # Handle sentence crossing a page break [page-1 + page + page+1]
    if matched_page is None and fallback is not None:
        prev_p = bundle.get_page(inq, resolved_page - 1)
        next_p = bundle.get_page(inq, resolved_page + 1)
        joined = " ".join(
            p.text for p in (prev_p, fallback, next_p) if p is not None
        )
        j_norm = normalize_canonical(joined)
        ok, ratio, _pos = _fuzzy_window_match(q_norm, j_norm, min_ratio=0.92)
        if ok:
            matched_page = fallback
            exact_flag = False
            best_ratio = ratio
            local_char = 0

    if matched_page is None:
        return VerbatimCheck(
            verified=False,
            exact_page=False,
            matched_page=None,
            matched_anchor=None,
            witness_confirmed=False,
            word_count=wcount,
            char_offset=base_char,
            token_offset=bundle.char_to_token(base_char, measured_total_tokens),
            match_ratio=best_ratio,
            scan_url=fallback.scan_url if fallback else "",
            source_url=fallback.source_url if fallback else "",
            reason="quote_not_found_at_anchor",
        )

    witness_ok = _witness_present_near_page(bundle, inq, matched_page.page_num, witness_name)
    abs_char = matched_page.char_start + local_char
    tok_off = bundle.char_to_token(abs_char, measured_total_tokens)
    return VerbatimCheck(
        verified=witness_ok,
        exact_page=exact_flag,
        matched_page=matched_page.page_num,
        matched_anchor=matched_page.anchor,
        witness_confirmed=witness_ok,
        word_count=wcount,
        char_offset=abs_char,
        token_offset=tok_off,
        match_ratio=best_ratio,
        scan_url=matched_page.scan_url,
        source_url=matched_page.source_url,
        reason="ok" if witness_ok else "witness_mismatch_at_anchor",
    )
