"""Temporary: where the memory goes on Linux. Run inside the image."""

import json
import subprocess
import sys


def mem(label):
    status = open("/proc/self/status").read()
    now = int(status.split("VmRSS:")[1].split()[0]) // 1024
    peak = int(status.split("VmHWM:")[1].split()[0]) // 1024
    return f"{label} {now}/{peak}"


def child(det_side, dpi, threads, detail):
    out = [mem("python")]
    if detail:
        import numpy  # noqa: F401

        out.append(mem("numpy"))
        import pymupdf  # noqa: F401

        out.append(mem("pymupdf"))
        import sqlalchemy.orm  # noqa: F401
        import fastapi  # noqa: F401

        out.append(mem("fastapi+sqlalchemy"))
        import langgraph.graph  # noqa: F401

        out.append(mem("langgraph"))
        import qdrant_client  # noqa: F401

        out.append(mem("qdrant_client"))
    import app.main  # noqa: F401

    out.append(mem("app"))
    import google.genai  # noqa: F401
    from fastembed import SparseTextEmbedding

    SparseTextEmbedding("Qdrant/bm25", cache_dir="data/models")
    from app.rag.store import get_store

    get_store()
    out.append(mem("genai+bm25+store"))
    import pymupdf

    from app.ingestion import ocr, parser

    with pymupdf.open() as text, pymupdf.open() as scan:
        for number in range(3):
            page = text.new_page()
            for line in range(40):
                words = f"{line}. Page {number}: hashing resolves collisions by chaining."
                page.insert_text((40, 50 + line * 18), words, fontsize=9)
            scan.new_page().insert_image(page.rect, stream=page.get_pixmap(dpi=200).tobytes("png"))
        content = scan.tobytes(deflate=True)
    out.append(mem("test pdf"))

    from functools import lru_cache

    from rapidocr import RapidOCR

    params = {
        "Global.log_level": "warning",
        "Global.use_cls": False,
        "Rec.rec_batch_num": 1,
        "Det.limit_type": "max",
        "Det.limit_side_len": det_side,
    }
    if threads:
        params["EngineConfig.onnxruntime.intra_op_num_threads"] = threads
        params["EngineConfig.onnxruntime.inter_op_num_threads"] = 1
    ocr._engine = lru_cache(lambda: RapidOCR(params=params))
    ocr._engine()
    out.append(mem("ocr loaded"))
    parser.OCR_DPI = dpi
    result = parser.parse_pdf(content, 5)
    found = sum(p.text.count("hashing") for p in result.pages)
    out.append(mem("ocr done"))
    out.append(f"lines {found}/120")
    print(f"det={det_side} dpi={dpi} threads={threads or 'auto'}: " + "; ".join(out))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        child(*json.loads(sys.argv[1]))
    else:
        for case in ([960, 150, 0, True], [960, 150, 1, False], [736, 130, 1, False], [640, 110, 1, False]):
            run = subprocess.run(
                [sys.executable, __file__, json.dumps(case)], capture_output=True, text=True
            )
            print("::notice::" + (run.stdout.strip() or f"{case} failed: {run.stderr[-300:]}"))
