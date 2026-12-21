import threading

# PyMuPDF is not thread-safe. Every use of it, in requests or the worker, holds this lock.
PDF_LOCK = threading.RLock()
