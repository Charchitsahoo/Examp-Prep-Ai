"""OCR for scanned pages, using models bundled with the rapidocr package."""

import ctypes
import gc
import sys
from functools import lru_cache

import numpy as np

from ..config import get_settings
from .layout import Block


@lru_cache
def _engine():
    from rapidocr import RapidOCR  # slow to import; only needed for scanned PDFs

    low = get_settings().low_memory
    params = {
        "Global.log_level": "warning",
        # Memory: find text on a smaller copy of the page (recognition still reads the
        # full image), one line at a time, without the upside-down line classifier.
        "Det.limit_type": "max",
        "Det.limit_side_len": 736 if low else 960,
        "Rec.rec_batch_num": 1,
        "Global.use_cls": False,
    }
    if low:  # each extra thread keeps buffers of its own
        params["EngineConfig.onnxruntime.intra_op_num_threads"] = 1
        params["EngineConfig.onnxruntime.inter_op_num_threads"] = 1
    return RapidOCR(params=params)


def ocr_blocks(image: np.ndarray) -> list[Block]:
    result = _engine()(image)
    if result.boxes is None or result.txts is None:
        return []
    blocks = []
    for box, text in zip(result.boxes, result.txts, strict=True):
        xs, ys = box[:, 0], box[:, 1]
        blocks.append(
            Block(float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max()), text)
        )
    return blocks


def trim() -> None:
    """Hand freed memory back to the system (Linux keeps it otherwise)."""
    gc.collect()
    if sys.platform.startswith("linux"):
        ctypes.CDLL("libc.so.6").malloc_trim(0)


def release() -> None:
    """Drop the OCR models once a document is read, and give the memory back."""
    _engine.cache_clear()
    trim()
