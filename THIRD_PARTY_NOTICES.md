# Third-Party Notices and Primary Source Credits

## Primary Historical Sources (1912 Public Domain Testimony)

1. **United States Senate Titanic Inquiry (April 19 – May 25, 1912)**
   - Public-domain scanned Government Printing Office (GPO) 1912 edition:
     Internet Archive (`https://archive.org/details/titanicdisaster00commgoog`, `NOT_IN_COPYRIGHT`).
   - Digitized transcript PDF (`USInq.pdf`) retrieved locally at runtime via the **Titanic Inquiry Project** (`https://www.titanicinquiry.org/`). Neither the PDF nor the full transcript text is redistributed in this repository; only short verified quotations (6–40 words) and reproducible fetch/SHA-256 verification scripts are included.

2. **British Wreck Commissioner's Inquiry (May 2 – July 3, 1912)**
   - Digitized transcript PDF (`BritishInquiry.pdf`) retrieved locally at runtime via the **Titanic Inquiry Project** (`https://www.titanicinquiry.org/`). Full text and PDFs are excluded from this repository; only short mechanically verified excerpts (6–40 words) with exact question-number citations (`Q.<M>`) are included.
   - Official 1912 British Inquiry Final Report (`losssteamshipti00titgoog`, U.S. Senate Document No. 933, Public Domain) is strictly held out from the model context and referenced solely for post-hoc historical comparison.

## Open-Source Software Licenses

- **Python Engine**: `openai` (Apache-2.0), `httpx` (BSD-3-Clause), `rank-bm25` (Apache-2.0), `numpy` (BSD-3-Clause), `pytest` (MIT), `ruff` (MIT).
- **Optional External System CLI**: Poppler (`pdftotext`, GPL-2.0+), invoked solely as an external subprocess when extracting text from local `.pdf` files; not bundled or linked in this repository.
- **Web Application**: React (MIT), Vite (MIT), Tailwind CSS (MIT), Lucide Icons (ISC).
- **Models & APIs**: SubQ Savant 1.4 and SubQ Snap 1.3 via Subquadratic (`https://subq.ai`).
