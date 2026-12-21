"""Does the backend survive with 512 MB, as on Render's free plan?

Runs the built image with a hard memory limit, uploads a scanned PDF, searches it, and
reports the memory used. Needs Docker, and `pip install httpx pymupdf`. A stand-in
answers the Gemini calls, so no key or quota is used.

    python deploy/memcheck.py IMAGE gemini|local
"""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pymupdf

PAGES = 10
BASE = "http://localhost:8000"


class FakeGemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "embedContents" in self.path.replace("batchE", "e"):
            vector = [1.0] + [0.0] * 767
            reply, status = {"embeddings": [{"values": vector} for _ in body["requests"]]}, 200
        else:
            # Extraction fails at once; this check is about memory, not extraction.
            reply, status = {"error": {"code": 400, "message": "not available here"}}, 400
        data = json.dumps(reply).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def scanned_pdf() -> bytes:
    with pymupdf.open() as text, pymupdf.open() as scan:
        for number in range(PAGES):
            page = text.new_page()
            for line in range(40):
                words = f"{line}. Page {number}: hashing resolves collisions by separate chaining."
                page.insert_text((40, 50 + line * 18), words, fontsize=10)
            picture = page.get_pixmap(dpi=200).tobytes("png")
            scan.new_page().insert_image(page.rect, stream=picture)
        return scan.tobytes(deflate=True)


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True).stdout.strip()


def megabytes() -> tuple[int, int]:
    """(peak of the server process, peak of the whole container including file cache)."""
    status = docker("exec", "memcheck", "cat", "/proc/1/status")
    process = int(status.split("VmHWM:")[1].split()[0]) // 1024
    container = int(docker("exec", "memcheck", "cat", "/sys/fs/cgroup/memory.peak") or 0)
    return process, container // 2**20


def run(image: str, provider: str) -> str:
    docker("rm", "-f", "memcheck")
    env = {
        "SECRET_KEY": "memory-check-secret-0123456789abcdef",
        "EMBEDDING_PROVIDER": provider,
        "GEMINI_API_KEY": "not-a-real-key",
        "GOOGLE_GEMINI_BASE_URL": "http://localhost:9999",
    }
    if os.environ.get("DATABASE_URL"):
        env["DATABASE_URL"] = os.environ["DATABASE_URL"]
    flags = [part for key, value in env.items() for part in ("-e", f"{key}={value}")]
    docker(
        "run", "-d", "--name", "memcheck", "--network", "host",
        "--memory", "512m", "--memory-swap", "512m", *flags, image,
    )  # fmt: skip
    web = httpx.Client(base_url=BASE, headers={"X-Requested-With": "memcheck"}, timeout=120)
    for _ in range(90):
        try:
            web.get("/health").raise_for_status()
            break
        except httpx.HTTPError:
            time.sleep(2)
    account = {"email": "m@example.com", "password": "memory-check-pass-1", "name": "M"}
    web.post("/auth/register", json=account).raise_for_status()
    idle = megabytes()[0]

    started = time.time()
    files = {"file": ("scan.pdf", scanned_pdf(), "application/pdf")}
    web.post("/documents/upload", files=files).raise_for_status()
    query = {"query": "how are hash collisions resolved"}
    peaks = (idle, 0)
    for _ in range(600):
        if docker("inspect", "-f", "{{.State.Running}}", "memcheck") != "true":
            break
        try:
            document = web.get("/documents").json()[0]
            peaks = megabytes()
        except httpx.HTTPError:
            time.sleep(1)
            continue
        if document["index_status"] in ("done", "failed") or document["status"] == "failed":
            break
        web.post("/search", json=query)  # people keep using the app during OCR
        time.sleep(3)
    seconds = int(time.time() - started)

    killed = docker("inspect", "-f", "{{.State.OOMKilled}}", "memcheck") == "true"
    if killed or docker("inspect", "-f", "{{.State.Running}}", "memcheck") != "true":
        return f"{provider}: FAILED, ran out of 512 MB (idle {idle} MB)"
    found = web.post("/search", json=query).json()
    peaks = megabytes()
    ok = document["index_status"] == "done" and found
    return (
        f"{provider}: {'PASSED' if ok else 'FAILED'} under a 512 MB limit. "
        f"Idle {idle} MB, process peak {peaks[0]} MB, container peak {peaks[1]} MB; "
        f"{PAGES} scanned pages read in {seconds} s, search returned {len(found)} passages."
    )


if __name__ == "__main__":
    server = ThreadingHTTPServer(("localhost", 9999), FakeGemini)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        result = run(sys.argv[1], sys.argv[2])
    except (httpx.HTTPError, IndexError, ValueError) as error:
        result = f"{sys.argv[2]}: FAILED, the server stopped answering ({type(error).__name__})"
    print(f"::notice::{result}")
    print(docker("logs", "--tail", "60", "memcheck"))
    sys.exit(0 if "PASSED" in result else 1)
