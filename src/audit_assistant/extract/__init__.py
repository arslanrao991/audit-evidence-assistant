"""Extractors turn a file into an ExtractedDocument.

Lesson 1: `pdf_local` (pypdf + heuristics, runs offline).
Lesson 2: `docintel` (Azure Document Intelligence layout model) will be added
here with the same return type, so nothing downstream changes.
"""

# Re-export so callers can write `from audit_assistant.extract import extract_pdf`
# without knowing which module implements it. In Lesson 2 we can change what
# this name points to (or add a choice between extractors) in one place.
from audit_assistant.extract.pdf_local import extract_pdf

# __all__ lists the public names of this package: what `from ... import *` exports
# and what readers should treat as the supported API.
__all__ = ["extract_pdf"]
