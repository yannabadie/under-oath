"""Corpus download, SHA-256 verification, page-anchored extraction, and witness indexing.

Strictly excludes the 1912 US Senate Digest of Testimony (PDF pp. 1158-1173) and the
British Inquiry closing speeches / final report (PDF pp. 1784-2253) from the model
corpus and all retrieval indices so held-out ground truth stays 100% leak-free.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

US_PDF_URL = "https://www.titanicinquiry.org/downloads/USInq.pdf"
UK_PDF_URL = "https://www.titanicinquiry.org/downloads/BritishInquiry.pdf"
US_PDF_SHA256 = "8d116b9e50248632b45ccf790917cc42127b7a91c0e76e73045483f823ef21ce"
UK_PDF_SHA256 = "7cc92d1c2c444024e444629eb18e224e845d744d2bd079dfca6d6464b8a706de"

IA_US_BASE = "https://archive.org/details/titanicdisaster00commgoog"
TIP_US_BASE = "https://www.titanicinquiry.org/USInq/AMInq01.php"
TIP_UK_BASE = "https://www.titanicinquiry.org/BOTInq/BOT01.php"

DEFAULT_CACHE_DIR = Path("/tmp/under-oath-corpus")

InquiryKind = Literal["US", "UK", "GENERIC"]


@dataclass(frozen=True)
class PageRecord:
    inquiry: InquiryKind
    page_num: int
    anchor: str
    text: str
    char_start: int
    char_end: int
    word_count: int
    source_url: str
    scan_url: str


@dataclass(frozen=True)
class WitnessSpan:
    id: str
    name: str
    surname: str
    role: str
    inquiry: InquiryKind
    page_start: int
    page_end: int
    char_start: int
    char_end: int
    token_start: int = 0
    token_end: int = 0


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_titanic_pdfs(cache_dir: Path = DEFAULT_CACHE_DIR) -> tuple[Path, Path]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    us_pdf = cache_dir / "USInq.pdf"
    uk_pdf = cache_dir / "BritishInquiry.pdf"
    for url, dest, expected in (
        (US_PDF_URL, us_pdf, US_PDF_SHA256),
        (UK_PDF_URL, uk_pdf, UK_PDF_SHA256),
    ):
        if not dest.exists():
            urllib.request.urlretrieve(url, dest)
        actual = sha256_file(dest)
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch for {dest.name}: got {actual}, expected {expected}")
    return us_pdf, uk_pdf


def _run_pdftotext(pdf_path: Path, out_txt: Path, *, layout: bool = False,
                   first_page: int | None = None, last_page: int | None = None) -> Path:
    if out_txt.exists() and out_txt.stat().st_size > 0:
        return out_txt
    cmd = ["pdftotext"]
    if layout:
        cmd.append("-layout")
    if first_page is not None:
        cmd.extend(["-f", str(first_page)])
    if last_page is not None:
        cmd.extend(["-l", str(last_page)])
    cmd.extend([str(pdf_path), str(out_txt)])
    subprocess.run(cmd, check=True)
    return out_txt


def _ia_scan_url_for_us_page(printed_page: int) -> str:
    # Internet Archive GPO 1912 scan (`titanicdisaster00commgoog`, NOT_IN_COPYRIGHT):
    # printed page N opens directly via `/page/{N}/mode/1up`
    return f"{IA_US_BASE}/page/{printed_page}/mode/1up"


def extract_us_pages(us_txt_path: Path) -> list[tuple[int, str]]:
    """Extract US Senate printed pages 1..1152 (strictly excluding Digest pp. 1153+)."""
    raw = us_txt_path.read_text(encoding="utf-8", errors="replace").replace("\f", "\n")
    digest_idx = raw.find("DIGEST OF TESTIMONY")
    if digest_idx < 0:
        raise ValueError("Could not locate 'DIGEST OF TESTIMONY' cutoff in USInq.txt")
    # Cut cleanly before Page 1153 header
    cut_idx = raw.rfind("Page 1153", 0, digest_idx)
    body = raw[: cut_idx if cut_idx > 0 else digest_idx]
    p1_idx = body.find("Page 1\n")
    if p1_idx < 0:
        raise ValueError("Could not locate 'Page 1' start in USInq.txt")
    body = body[p1_idx:]

    # Match standalone or slightly indented Page N markers strictly monotonically 1..1152
    matches = list(re.finditer(r"(?m)^\s*Page\s+(\d+)\s*$", body))
    mono: list[tuple[int, int, int]] = []
    last = 0
    for m in matches:
        n = int(m.group(1))
        if last < n <= 1152:
            mono.append((n, m.start(), m.end()))
            last = n

    pages: list[tuple[int, str]] = []
    for i, (pno, _s, end_pos) in enumerate(mono):
        nxt = mono[i + 1][1] if i + 1 < len(mono) else len(body)
        txt = _normalize_page_text(body[end_pos:nxt])
        if txt:
            pages.append((pno, txt))
    return pages


def extract_uk_pages(uk_txt_path: Path) -> list[tuple[int, str]]:
    """Extract British Inquiry witness testimony PDF pages 7..1783 (excluding speeches)."""
    raw_pages = uk_txt_path.read_text(encoding="utf-8", errors="replace").split("\f")
    if len(raw_pages) < 1783:
        raise ValueError(f"Expected >= 1783 pages in BritishInquiry.txt, got {len(raw_pages)}")
    pages: list[tuple[int, str]] = []
    for pdf_page in range(7, 1784):
        txt = _normalize_page_text(raw_pages[pdf_page - 1])
        if txt:
            pages.append((pdf_page, txt))
    return pages


def _normalize_page_text(text: str) -> str:
    # Collapse excessive blank lines while preserving line breaks & verbatim wording
    lines = [line.rstrip() for line in text.splitlines()]
    out: list[str] = []
    blank = 0
    for line in lines:
        if not line.strip():
            blank += 1
            if blank <= 1:
                out.append("")
        else:
            blank = 0
            out.append(line)
    return "\n".join(out).strip()


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s[:48] or "witness"


def _extract_witnesses(pages: list[PageRecord]) -> list[WitnessSpan]:
    """Deterministically detect sworn witness testimony spans across US & UK pages."""
    spans_raw: list[tuple[str, str, str, InquiryKind, int, int]] = []

    us_sworn_re = re.compile(
        r"(?m)^\s*(?:TESTIMONY OF\s+)?((?:Mr\.|Mrs\.|Miss|Capt\.|Captain|Col\.|Colonel|"
        r"Maj\.|Major|Dr\.|Sir|Lady|Countess|Second Officer|Third Officer|Fourth Officer|"
        r"Fifth Officer)?\s*[A-Z][A-Za-z.\-']+(?:\s+[A-Z][A-Za-z.\-']+){0,4})\s*,\s*"
        r"(?:being\s+(?:first\s+)?duly\s+sworn|previously\s+sworn|recalled|having\s+been\s+previously\s+sworn)"
    )
    uk_sworn_re = re.compile(
        r"(?m)^\s*([A-Z][A-Z .'-]{2,40}?)\s*,?\s*(?:Sworn|Recalled)\s*\.?\s*$"
    )
    uk_sworn_re2 = re.compile(
        r"(?m)^\s*([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})\s*,\s*Sworn\.?"
    )

    seen_starts: set[tuple[str, int]] = set()
    for p in pages:
        if p.inquiry == "US":
            for m in us_sworn_re.finditer(p.text):
                raw_name = " ".join(m.group(1).split())
                clean_name = re.sub(r"^(?:Mr\.|Mrs\.|Miss|Capt\.|Captain|Col\.|Maj\.|Dr\.|Sir)\s+", "", raw_name)
                if len(clean_name) < 3 or clean_name.upper().startswith("SENATOR"):
                    continue
                key = (clean_name.lower(), p.page_num)
                if key in seen_starts:
                    continue
                seen_starts.add(key)
                surname = clean_name.split()[-1].strip(".,")
                spans_raw.append((clean_name, surname, "", "US", p.page_num, p.char_start + m.start()))
        elif p.inquiry == "UK":
            for pat in (uk_sworn_re, uk_sworn_re2):
                for m in pat.finditer(p.text):
                    raw_name = " ".join(m.group(1).split()).title()
                    if len(raw_name) < 4 or any(w in raw_name.lower() for w in ("commissioner", "attorney", "day", "inquiry")):
                        continue
                    key = (raw_name.lower(), p.page_num)
                    if key in seen_starts:
                        continue
                    seen_starts.add(key)
                    surname = raw_name.split()[-1].strip(".,")
                    spans_raw.append((raw_name, surname, "", "UK", p.page_num, p.char_start + m.start()))

    spans_raw.sort(key=lambda x: x[5])
    result: list[WitnessSpan] = []
    id_counts: dict[str, int] = {}
    for i, (name, surname, role, inq, p_start, c_start) in enumerate(spans_raw):
        if i + 1 < len(spans_raw) and spans_raw[i + 1][3] == inq:
            p_end = max(p_start, spans_raw[i + 1][4])
            c_end = spans_raw[i + 1][5]
        else:
            inq_pages = [p for p in pages if p.inquiry == inq]
            p_end = inq_pages[-1].page_num if inq_pages else p_start
            c_end = inq_pages[-1].char_end if inq_pages else c_start + 1000
        base_id = f"{inq.lower()}-{_slugify(surname)}"
        id_counts[base_id] = id_counts.get(base_id, 0) + 1
        wid = base_id if id_counts[base_id] == 1 else f"{base_id}-{id_counts[base_id]}"
        result.append(
            WitnessSpan(
                id=wid,
                name=name,
                surname=surname,
                role=role,
                inquiry=inq,
                page_start=p_start,
                page_end=p_end,
                char_start=c_start,
                char_end=c_end,
            )
        )
    return result


class CorpusBundle:
    """In-memory indexed corpus with canonical byte-stable prefix and anchor lookup."""

    def __init__(
        self,
        pages: list[PageRecord],
        witnesses: list[WitnessSpan],
        prefix_text: str,
        metadata: dict[str, object],
    ) -> None:
        self.pages = pages
        self.witnesses = witnesses
        self.prefix_text = prefix_text
        self.metadata = metadata
        self.by_anchor: dict[str, PageRecord] = {p.anchor: p for p in pages}
        self.by_key: dict[tuple[str, int], PageRecord] = {(p.inquiry, p.page_num): p for p in pages}
        self.uk_q_to_page: dict[int, int] = {}
        for p in pages:
            if p.inquiry != "UK":
                continue
            for m in re.finditer(r"(?:^|\s)(\d{1,5})\.\s", p.text):
                q = int(m.group(1))
                if 1 <= q <= 26000 and q not in self.uk_q_to_page:
                    self.uk_q_to_page[q] = p.page_num

    def resolve_uk_question_page(self, question_num: int) -> int | None:
        return self.uk_q_to_page.get(int(question_num))

    @property
    def total_chars(self) -> int:
        return len(self.prefix_text)

    @property
    def total_words(self) -> int:
        return sum(p.word_count for p in self.pages)

    def char_to_token(self, char_offset: int, measured_total_tokens: int) -> int:
        if self.total_chars <= 0 or measured_total_tokens <= 0:
            return int(char_offset / 3.85)
        return int(round((char_offset / self.total_chars) * measured_total_tokens))

    def get_page(self, inquiry: str, page_num: int) -> PageRecord | None:
        return self.by_key.get((inquiry.upper(), int(page_num)))

    def save_cache(self, cache_dir: Path = DEFAULT_CACHE_DIR) -> Path:
        cache_dir.mkdir(parents=True, exist_ok=True)
        out = cache_dir / "corpus_bundle.json"
        payload = {
            "metadata": self.metadata,
            "pages": [asdict(p) for p in self.pages],
            "witnesses": [asdict(w) for w in self.witnesses],
        }
        out.write_text(json.dumps(payload), encoding="utf-8")
        (cache_dir / "corpus_prefix.txt").write_text(self.prefix_text, encoding="utf-8")
        return out

    @classmethod
    def load_cache(cls, cache_dir: Path = DEFAULT_CACHE_DIR) -> CorpusBundle:
        data = json.loads((cache_dir / "corpus_bundle.json").read_text(encoding="utf-8"))
        prefix = (cache_dir / "corpus_prefix.txt").read_text(encoding="utf-8")
        pages = [PageRecord(**p) for p in data["pages"]]
        witnesses = [WitnessSpan(**w) for w in data["witnesses"]]
        return cls(pages=pages, witnesses=witnesses, prefix_text=prefix, metadata=data["metadata"])


def build_titanic_corpus(cache_dir: Path = DEFAULT_CACHE_DIR, *, force: bool = False) -> CorpusBundle:
    bundle_path = cache_dir / "corpus_bundle.json"
    prefix_path = cache_dir / "corpus_prefix.txt"
    if not force and bundle_path.exists() and prefix_path.exists():
        return CorpusBundle.load_cache(cache_dir)

    us_pdf, uk_pdf = ensure_titanic_pdfs(cache_dir)
    us_txt = _run_pdftotext(us_pdf, cache_dir / "USInq.txt")
    uk_txt = _run_pdftotext(uk_pdf, cache_dir / "BritishInquiry.txt")
    _run_pdftotext(
        us_pdf,
        cache_dir / "USInq_digest_layout.txt",
        layout=True,
        first_page=1158,
        last_page=1173,
    )

    us_raw_pages = extract_us_pages(us_txt)
    uk_raw_pages = extract_uk_pages(uk_txt)

    header = (
        "=== UNDER OATH: OFFICIAL 1912 TITANIC INQUIRY TRANSCRIPTS ===\n"
        "PART 1: UNITED STATES SENATE HEARINGS (APRIL 19 - MAY 25, 1912) — ANCHORS [US p.N]\n"
        "PART 2: BRITISH WRECK COMMISSIONER'S INQUIRY (MAY 2 - JULY 3, 1912) — ANCHORS [UK p.N]\n"
        "NOTE: Official 1912 Digest of Testimony, closing speeches, and final reports are strictly excluded.\n\n"
    )
    parts: list[str] = [header]
    cursor = len(header)
    pages: list[PageRecord] = []

    for pno, txt in us_raw_pages:
        anchor = f"[US p.{pno}]"
        block = f"{anchor}\n{txt}\n\n"
        c_start = cursor
        c_end = cursor + len(block)
        pages.append(
            PageRecord(
                inquiry="US",
                page_num=pno,
                anchor=anchor,
                text=txt,
                char_start=c_start,
                char_end=c_end,
                word_count=len(txt.split()),
                source_url=TIP_US_BASE,
                scan_url=_ia_scan_url_for_us_page(pno),
            )
        )
        parts.append(block)
        cursor = c_end

    uk_sep = "\n=== PART 2: BRITISH INQUIRY TESTIMONY ===\n\n"
    parts.append(uk_sep)
    cursor += len(uk_sep)

    for pno, txt in uk_raw_pages:
        anchor = f"[UK p.{pno}]"
        block = f"{anchor}\n{txt}\n\n"
        c_start = cursor
        c_end = cursor + len(block)
        pages.append(
            PageRecord(
                inquiry="UK",
                page_num=pno,
                anchor=anchor,
                text=txt,
                char_start=c_start,
                char_end=c_end,
                word_count=len(txt.split()),
                source_url=TIP_UK_BASE,
                scan_url="",
            )
        )
        parts.append(block)
        cursor = c_end

    prefix_text = "".join(parts)
    witnesses = _extract_witnesses(pages)
    prefix_sha = hashlib.sha256(prefix_text.encode("utf-8")).hexdigest()
    metadata = {
        "us_pdf_sha256": US_PDF_SHA256,
        "uk_pdf_sha256": UK_PDF_SHA256,
        "prefix_sha256": prefix_sha,
        "us_pages_count": len(us_raw_pages),
        "uk_pages_count": len(uk_raw_pages),
        "total_pages_count": len(pages),
        "total_chars": len(prefix_text),
        "total_words": sum(p.word_count for p in pages),
        "witnesses_detected": len(witnesses),
        "held_out_excluded": [
            "USInq.pdf pp. 1158-1173 (1912 Senate Digest of Testimony)",
            "BritishInquiry.pdf pp. 1784-2253 (Closing speeches & addresses)",
            "Senate Doc 933 / British Inquiry Final Report",
        ],
    }
    bundle = CorpusBundle(pages=pages, witnesses=witnesses, prefix_text=prefix_text, metadata=metadata)
    bundle.save_cache(cache_dir)
    return bundle


def load_generic_directory(directory: Path) -> CorpusBundle:
    """Generalist loader for `underoath sweep ./transcripts/` on any folder of .txt/.md/.pdf."""
    files = sorted(
        p for p in directory.rglob("*")
        if p.is_file() and p.suffix.lower() in {".txt", ".md", ".pdf"}
    )
    if not files:
        raise ValueError(f"No .txt, .md, or .pdf transcript files found under {directory}")

    header = f"=== UNDER OATH: SWORN TRANSCRIPT CORPUS ({directory.name}) ===\n\n"
    parts = [header]
    cursor = len(header)
    pages: list[PageRecord] = []
    page_counter = 0

    for fp in files:
        if fp.suffix.lower() == ".pdf":
            res = subprocess.run(["pdftotext", str(fp), "-"], capture_output=True, text=True, check=True)
            raw_chunks = [c.strip() for c in res.stdout.split("\f") if c.strip()]
        else:
            content = fp.read_text(encoding="utf-8", errors="replace").strip()
            raw_chunks = [content[i : i + 3000] for i in range(0, len(content), 3000)] if content else []
        for idx, chunk in enumerate(raw_chunks, start=1):
            page_counter += 1
            anchor = f"[{fp.name} p.{idx}]"
            block = f"{anchor}\n{chunk}\n\n"
            pages.append(
                PageRecord(
                    inquiry="GENERIC",
                    page_num=page_counter,
                    anchor=anchor,
                    text=chunk,
                    char_start=cursor,
                    char_end=cursor + len(block),
                    word_count=len(chunk.split()),
                    source_url=str(fp.relative_to(directory)),
                    scan_url="",
                )
            )
            parts.append(block)
            cursor += len(block)

    prefix_text = "".join(parts)
    metadata = {
        "source_dir": str(directory),
        "files_count": len(files),
        "total_pages_count": len(pages),
        "total_chars": len(prefix_text),
        "total_words": sum(p.word_count for p in pages),
        "prefix_sha256": hashlib.sha256(prefix_text.encode("utf-8")).hexdigest(),
    }
    return CorpusBundle(pages=pages, witnesses=[], prefix_text=prefix_text, metadata=metadata)
