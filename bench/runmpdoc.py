"""Generate resumable MPDocBench document outputs with the OCR Duet CLI."""

import fcntl
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .fetch import mpdoc_page_number, read_json

DEEPSEEK_GROUNDING = "<|grounding|>Convert the document to markdown."


def settings_for(model, mode):
    if model == "unlimited":
        return {"generation": "fused", "chunk_pages": 28, "token_cap": 32768,
                "temperature": 0, "crop_mode": "base", "prompt": "Multi page parsing.",
                "ngram_size": 35, "ngram_window": 1024, "ngram_exempt_token_ids": []}
    return {"generation": "per-page", "token_cap": 8192, "temperature": 0,
            "crop_mode": mode, "prompt": DEEPSEEK_GROUNDING}


def run_documents(run, documents, binary, model, pack_dir, mode):
    settings = settings_for(model, mode)
    with (run / ".generate.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name, (_, pages) in documents.items():
            output = run / f"{name}.md"
            stats = run / f"{name}.stats.json"
            fused = settings["generation"] == "fused"
            if fused and output.is_file():
                if not stats.is_file():
                    raise ValueError(f"Published document has no token stats: {output}")
                continue
            page_output = run / name
            if not fused and all((page_output / f"{page.stem}.md").is_file() for page in pages):
                continue
            with TemporaryDirectory(dir=run, prefix=".document-") as directory:
                temporary = Path(directory)
                images = temporary / "images"
                images.mkdir()
                for page in pages:
                    staged = f"page_{mpdoc_page_number(page):08d}.jpg" if fused else page.name
                    (images / staged).symlink_to(page)
                command = [binary, str(images), "--model", model, "--model-path", pack_dir,
                           "--mode", mode, "--max-tokens", str(settings["token_cap"])]
                if fused:
                    draft = temporary / "output.md"
                    draft_stats = temporary / "stats.json"
                    with draft.open("wb") as stream:
                        subprocess.run([*command, "--fused", "--chunk-pages", str(settings["chunk_pages"]),
                                        "--stats-file", str(draft_stats)],
                                       stdout=stream, check=True)
                    chunks = read_json(draft_stats)["chunks"]
                    if any(chunk["token_cap"] != settings["token_cap"] for chunk in chunks):
                        raise ValueError(f"{name}: a chunk's token cap differs from {settings['token_cap']}")
                    expected_chunks = (len(pages) + settings["chunk_pages"] - 1) // settings["chunk_pages"]
                    if len(chunks) != expected_chunks:
                        raise ValueError(f"Expected {expected_chunks} generation chunks for {name}")
                    # Publish Markdown last so an interrupted stats write never looks complete.
                    draft_stats.replace(stats)
                    draft.replace(output)
                else:
                    subprocess.run([*command, "--out-dir", str(page_output), "--prompt", settings["prompt"]],
                                   stdout=subprocess.DEVNULL, check=True)
