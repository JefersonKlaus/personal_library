"""PDFium (the PDF engine of pypdfium2) is not thread-safe, not even with different
documents: every use in the app goes through this lock (the reader, the covers and the
conversion to EPUB can run in different threads)."""
from __future__ import annotations

import threading

PDFIUM_LOCK = threading.RLock()
