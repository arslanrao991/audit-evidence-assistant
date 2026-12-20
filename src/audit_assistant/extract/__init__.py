"""Extractors turn a file into an ExtractedDocument.

Lesson 1: `pdf_local` (pypdf + heuristics, runs offline).
Lesson 2: `docintel` (Azure Document Intelligence layout model) will be added
here with the same return type, so nothing downstream changes.
"""

from audit_assistant.extract.pdf_local import extract_pdf

__all__ = ["extract_pdf"]
