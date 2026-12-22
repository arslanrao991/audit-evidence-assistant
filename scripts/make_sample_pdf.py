"""Generate a small, made-up audit manual PDF to practise on.

The text is invented for this project (no copyright issues), but it is shaped
like a real firm methodology document: numbered parts and sections, a running
header and footer, page numbers, long legal-style paragraphs and a table.

    python scripts/make_sample_pdf.py
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table

OUT = Path("data/samples/sample_audit_manual.pdf")

# Each entry: (heading text, heading level, list of paragraphs).
# Two tricks to exercise the chunker:
#  - `"..." * 3` repeats a paragraph to make a section long enough that the
#    chunker may have to split it (try --max-tokens 80 to see the split).
#  - the special string "TABLE" marks where the materiality table goes.
SECTIONS = [
    ("1 Introduction", 1, [
        "This manual sets out the audit methodology that engagement teams apply to statutory audits of "
        "financial statements. It applies to every engagement accepted on or after 1 July 2026.",
        "Engagement partners are responsible for ensuring that the team understands and follows this manual. "
        "Departures from the methodology must be documented, approved by the engagement partner and reviewed "
        "by the quality reviewer before the audit report is signed.",
    ]),
    ("2 Planning the audit", 1, [
        "Planning begins once the engagement letter has been signed. The team obtains an understanding of the "
        "entity, its environment, its applicable financial reporting framework and its system of internal control.",
    ]),
    ("2.1 Understanding the entity", 2, [
        "The team documents the nature of the entity, its ownership and governance structure, its key revenue "
        "streams, significant suppliers and customers, and any related parties identified. " * 3,
        "Inquiries are made of management and, where appropriate, of those charged with governance. The results "
        "of inquiries are corroborated with other evidence wherever possible, because inquiry alone does not "
        "provide sufficient appropriate audit evidence.",
    ]),
    ("2.2 Risk assessment", 2, [
        "Risks of material misstatement are assessed at the financial statement level and at the assertion level "
        "for each significant class of transactions, account balance and disclosure. " * 4,
        "Revenue recognition is presumed to be a significant risk unless the team documents why the presumption "
        "is rebutted. Management override of controls is always treated as a significant risk.",
    ]),
    ("3 Materiality", 1, [
        "Materiality is set during planning and revisited throughout the audit as new information becomes available.",
    ]),
    ("3.1 Overall materiality", 2, [
        "Overall materiality is determined by applying a percentage to a chosen benchmark. The benchmark reflects "
        "the measure that users of the financial statements are most likely to focus on.",
        "TABLE",
        "The team documents the benchmark chosen, the percentage applied and the reasons for both. Where the "
        "percentage falls outside the ranges above, the quality reviewer must approve the judgement.",
    ]),
    ("3.2 Performance materiality", 2, [
        "Performance materiality is set below overall materiality to reduce to an appropriately low level the "
        "probability that uncorrected and undetected misstatements exceed overall materiality. It is normally set "
        "between 50% and 75% of overall materiality, with the lower end used for first-year audits or where "
        "misstatements were found in prior periods.",
    ]),
    ("3.3 Clearly trivial threshold", 2, [
        "Misstatements below the clearly trivial threshold need not be accumulated. The threshold is normally 5% "
        "of overall materiality and must not exceed 10%.",
    ]),
    ("4 Audit evidence", 1, [
        "Audit evidence must be sufficient and appropriate. Sufficiency is the quantity of evidence; "
        "appropriateness is its quality, meaning its relevance and reliability.",
        "Evidence obtained directly by the auditor, for example by observation or external confirmation, is more "
        "reliable than evidence obtained indirectly or by inference. Original documents are more reliable than "
        "photocopies, scans or facsimiles. " * 3,
    ]),
]

# The table that pypdf will flatten into a run of words (see chunk 0005 after
# ingest), and that Document Intelligence will recover properly in Lesson 2.
TABLE_ROWS = [
    ["Benchmark", "Typical range", "When to use"],
    ["Profit before tax", "5% - 10%", "Profit-oriented entities with stable earnings"],
    ["Total revenue", "0.5% - 1%", "Volatile or loss-making entities"],
    ["Total assets", "1% - 2%", "Asset-based entities such as investment funds"],
    ["Total expenses", "1% - 2%", "Not-for-profit and public sector entities"],
]


def header_footer(canvas, doc):
    """Draw a running header and a page number on every page.

    These are deliberately the kind of boilerplate a real manual has. The
    extractor must remove them (find_repeated_lines and PAGE_NUMBER in
    pdf_local.py), otherwise "Internal Use Only" would end up in every chunk.
    """
    # saveState/restoreState: change font for this drawing only, then put it back.
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.drawString(2 * cm, A4[1] - 1.2 * cm, "Firm Audit Methodology Manual - Internal Use Only")
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {doc.page}")
    canvas.restoreState()


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()  # reportlab's built-in fonts/sizes for headings and body text
    # reportlab's "platypus" layout engine: you build a list of flowables (the
    # "story") and it flows them onto pages, wrapping lines and breaking pages.
    story = []
    for i, (heading, level, paragraphs) in enumerate(SECTIONS):
        # Start every top-level section on a new page, so chunks get different
        # page numbers and we can check page citations.
        if level == 1 and i > 0:
            story.append(PageBreak())
        story.append(Paragraph(heading, styles["Heading1" if level == 1 else "Heading2"]))
        for text in paragraphs:
            if text == "TABLE":
                story.append(Table(TABLE_ROWS))
            else:
                story.append(Paragraph(text.strip(), styles["BodyText"]))
            story.append(Spacer(1, 6))
    # title= is stored in the PDF metadata; extract_pdf() reads it as the document title.
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, title="Firm Audit Methodology Manual")
    doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
