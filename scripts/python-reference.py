#!/usr/bin/env python3
"""python-reference.py — regenerate the mlx-vlm reference outputs in Fixtures/python/.

Each row of Fixtures/MANIFEST.json names a `python` reference: what mlx-vlm produces for
the same pack, pixels, prompt and settings the Swift port runs in this repo. This script
produces those files with mlx-vlm's standard path and nothing else:

- The tokenizer is the pack's own `tokenizer.json`, loaded with
  `PreTrainedTokenizerFast.from_pretrained(pack)` — what mlx-vlm's UnlimitedOCRProcessor
  does, and what `AutoTokenizer` resolves to for the DeepSeek pack
  (`tokenizer_class: TokenizersBackend`). Never `LlamaTokenizerFast`: under transformers
  5.x it rebuilds a Llama Metaspace pre-tokenizer and ignores the pack's ByteLevel one, so
  ordinary text gets the wrong ids ("Hello world" -> [42, 6629, 10030] instead of
  [19923, 2058]).
- DeepSeek-OCR (mlx-community/DeepSeek-OCR-4bit): `mlx_vlm.load()` fails on this pack
  because `AutoProcessor` needs the repo's torch remote code only to resolve a tokenizer
  class. The script registers DeepseekOCRProcessor for `deepseekocr` with a
  `from_pretrained` that builds it from the pack tokenizer plus `processor_config.json`
  (the same shape as mlx-vlm's own UnlimitedOCRProcessor.from_pretrained), then calls
  `mlx_vlm.load()` as usual. Gundam mode, tile cap 9 (mlx-vlm default).
- Unlimited-OCR (mlx-community/Unlimited-OCR-6bit): the pack ships `model_type:
  unlimited-ocr`, so `mlx_vlm.load()` takes it as it is. Per-page rows run gundam with
  Unlimited's tile cap 32 (mlx-vlm default for that processor).
- Unlimited-OCR fused rows ("Multi page parsing."): all pages of a chunk in one generation,
  base mode (`cropping=False, image_size=1024`), chunks of 28 pages joined by `<PAGE>`,
  and the no-repeat n-gram guard the Swift fused path runs (n=35 over the last 1024
  prompt+generated tokens, SlidingWindowNoRepeatNGramProcessor.unlimitedOCRMultiPage).
  mlx-vlm has no such processor, so it is passed as a `logits_processors` entry.
- Unlimited-OCR-2 fused uses the pack card's recipe: `Multi page parsing.`, all
  pages in one request at 1024² base with page markers, temperature 0, 16384 max
  tokens, and no repetition guard. See:
  https://huggingface.co/mlx-community/Unlimited-OCR-2-8bit
- OCR-2 rows use their manifest's exact pack revision. DeepSeek-OCR-2 builds the v2
  processor with its pack tokenizer; Unlimited-OCR-2 uses the page layout from the pack.
- Greedy (temperature 0); max tokens 8192 per page, 32768 per Unlimited-OCR fused
  chunk and 16384 for Unlimited-OCR-2 fused; mlx-vlm's default chunked prefill (2048-token chunks, then the last prompt
  token alone).
- Follow-up rows generate the first answer, then render the full chat with both
  images and generate turn 2 with a fresh cache.
- PDF rows run on the bitmaps the Swift CLI renders. Dump them first, one directory per
  PDF stem, and pass the parent with --pages-root:

      swift run -c release ocrduet Fixtures/sample.pdf --model unlimited --fused \\
          --max-tokens 1 --dump-pages /tmp/pages/sample

Usage (from the repository root, in a Python environment with `mlx-vlm==0.8.0`, the current release):

    python scripts/python-reference.py --pages-root /tmp/pages            # every row
    python scripts/python-reference.py --pages-root /tmp/pages --name sample.deepseek
    python scripts/python-reference.py --input Fixtures/alice.pdf --model unlimited \\
        --fused --pages-root /tmp/pages --out /tmp/alice.python.txt       # ad hoc

Each generation logs its prompt length, the non-image prompt ids and whether chunked
prefill ran; `--ids-only` stops there without generating (the tokenizer proof).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import mlx.core as mx
import numpy as np

DEEPSEEK = ("mlx-community/DeepSeek-OCR-4bit", "4958b6b0d46d7dc3cf27556989dab659996ea426")
UNLIMITED = ("mlx-community/Unlimited-OCR-6bit", "81c32b22db25652dacb0276d8d208619d2c5d7c9")
PACKS = {
    "deepseek": DEEPSEEK,
    "unlimited": UNLIMITED,
    "deepseek-ocr-2": ("mlx-community/DeepSeek-OCR-2-8bit", "17e005594620469a9aca994d21834f9886cc0b69"),
    "unlimited-ocr-2": ("mlx-community/Unlimited-OCR-2-8bit", "455c2df42a9df93fe4fbd945784d635d74b6261c"),
}
REGISTERED_PROMPT = {
    "deepseek": "Free OCR.",
    "unlimited": "document parsing.",
    "deepseek-ocr-2": "Free OCR.",
    "unlimited-ocr-2": "Multi page parsing.",
}
MODEL_TYPES = {
    "deepseek": "deepseekocr",
    "deepseek-ocr-2": "deepseekocr_2",
    "unlimited": "unlimited-ocr",
    "unlimited-ocr-2": "unlimited-ocr",
}
TILE_CAP = {"deepseek": 9, "unlimited": 32, "deepseek-ocr-2": 6, "unlimited-ocr-2": 16}
FUSED_PROMPT = "Multi page parsing."
FUSED_CHUNK_PAGES = 28
FUSED_MAX_TOKENS = {"unlimited": 32768, "unlimited-ocr-2": 16384}
PAGE_MARKER = "<PAGE>"
FOLLOW_UP_SEPARATOR = "\n\n----- follow-up -----\n\n"
NGRAM_SIZE, NGRAM_WINDOW = 35, 1024
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


def log(*parts):
    print("[python-reference]", *parts, file=sys.stderr, flush=True)


def snapshot(repo, revision):
    from huggingface_hub import snapshot_download

    return Path(snapshot_download(repo, revision=revision))


def fixture_pack(row):
    if "pack" not in row:
        return PACKS[row["model"]]
    repository, separator, revision = row["pack"].partition("@")
    if not separator or not repository or not revision:
        raise ValueError(f"Expected an exact Hub revision for {row['name']}: {row['pack']}")
    return repository, revision


def load_deepseek(kind, spec):
    from transformers import PreTrainedTokenizerFast

    from mlx_vlm import load
    from mlx_vlm.models.base import install_auto_processor_patch
    if kind == "deepseek-ocr-2":
        from mlx_vlm.models.deepseekocr_2.processing_deepseekocr import DeepseekOCR2Processor
        processor_type = DeepseekOCR2Processor
    else:
        from mlx_vlm.models.deepseekocr.processing_deepseekocr import DeepseekOCRProcessor
        processor_type = DeepseekOCRProcessor

    class PackTokenizerDeepseekOCRProcessor(processor_type):
        @classmethod
        def from_pretrained(cls, path, **kwargs):
            path = Path(path)
            cfg = json.loads((path / "processor_config.json").read_text(encoding="utf-8"))
            cfg.pop("processor_class", None)
            return cls(tokenizer=PreTrainedTokenizerFast.from_pretrained(path), **cfg)

    install_auto_processor_patch(MODEL_TYPES[kind], PackTokenizerDeepseekOCRProcessor)
    pack = snapshot(*spec)
    model, processor = load(str(pack))
    return model, processor, pack


def load_unlimited(spec):
    import mlx_vlm.models.unlimited_ocr  # noqa: F401  registers UnlimitedOCRProcessor
    from mlx_vlm import load

    src = snapshot(*spec)
    model, processor = load(str(src))
    return model, processor, src


class NoRepeatNGram:
    """Bans every token that would complete an n-gram already present in the last
    `window` prompt+generated tokens — SlidingWindowNoRepeatNGramProcessor's CPU rule."""

    def __init__(self, n=NGRAM_SIZE, window=NGRAM_WINDOW):
        self.n, self.window = n, window

    def __call__(self, tokens, logits):
        history = np.array(tokens).tolist()
        n = self.n
        if len(history) < n:
            return logits
        prefix = history[-(n - 1):]
        banned = set()
        for i in range(max(0, len(history) - self.window), len(history) - n + 1):
            if history[i:i + n - 1] == prefix:
                banned.add(history[i + n - 1])
        if not banned:
            return logits
        mask = np.zeros(logits.shape[-1], dtype=bool)
        mask[sorted(banned)] = True
        return mx.where(mx.array(mask)[None, :], mx.array(-float("inf"), dtype=logits.dtype), logits)


def pages_for(input_path, pages_root):
    p = Path(input_path)
    if p.is_dir():
        return sorted(str(x) for x in p.iterdir() if x.suffix.lower() in IMAGE_EXTENSIONS)
    if p.suffix.lower() in IMAGE_EXTENSIONS:
        return [str(p)]
    if pages_root is None:
        raise SystemExit(f"{input_path} is a PDF: dump its pages with ocrduet --dump-pages and pass --pages-root")
    d = Path(pages_root) / p.stem
    pages = sorted(str(x) for x in d.glob("page-*.png"))
    if not pages:
        raise SystemExit(f"no page-*.png under {d}")
    return pages


class Runner:
    def __init__(self, ids_only=False):
        self.loaded = {}
        self.ids_only = ids_only

    def get(self, kind, spec):
        key = (kind, spec)
        if key not in self.loaded:
            log("loading", kind, *spec)
            self.loaded[key] = (
                load_deepseek(kind, spec) if kind.startswith("deepseek") else load_unlimited(spec)
            )
            proc = self.loaded[key][1]
            log("tokenizer", type(proc.tokenizer).__name__, "Hello world ->",
                proc.tokenizer.encode("Hello world", add_special_tokens=False))
        return self.loaded[key]

    def one(self, kind, spec, images, prompt_text, max_tokens, fused):
        from mlx_vlm import generate
        from mlx_vlm.generate.common import _chunked_prefill_enabled
        from mlx_vlm.prompt_utils import apply_chat_template

        model, processor, _ = self.get(kind, spec)
        prompt = apply_chat_template(processor, model.config, prompt_text, num_images=len(images))
        seen = {}
        original = processor.process_one

        def recording(*a, **k):
            out = original(*a, **k)
            ids = np.array(out["input_ids"]).tolist()[0]
            mask = np.array(out["images_seq_mask"]).tolist()[0]
            seen.update(n_ids=len(ids), mask_sum=int(sum(mask)),
                        non_image=[(i, t) for i, (t, m) in enumerate(zip(ids, mask)) if not m])
            return out

        processor.process_one = recording
        kwargs = dict(cropping=False, image_size=1024) if fused else {}
        try:
            if self.ids_only:
                from mlx_vlm.utils import prepare_inputs

                prepare_inputs(processor, images=images, prompts=prompt,
                               image_token_index=getattr(model.config, "image_token_index", None), **kwargs)
                text, n_gen = "", 0
            else:
                result = generate(model=model, processor=processor, image=images, prompt=prompt,
                                  max_tokens=max_tokens, temperature=0.0, verbose=False,
                                  logits_processors=[NoRepeatNGram()] if fused and kind == "unlimited" else None, **kwargs)
                text, n_gen = result.text, getattr(result, "generation_tokens", None)
        finally:
            processor.process_one = original
        # 0.8.0 chunks every prompt over one token and runs its last token alone.
        chunked = seen.get("n_ids", 0) > 1 and _chunked_prefill_enabled(model)
        info = dict(rendered_prompt=prompt, prompt_tokens=seen.get("n_ids"), image_tokens=seen.get("mask_sum"),
                    non_image_ids=seen.get("non_image"), generated_tokens=n_gen, chunked_prefill=chunked)
        log(f"{kind} pages={len(images)} prompt={prompt!r} n_ids={info['prompt_tokens']} "
            f"mask_sum={info['image_tokens']} non_image={info['non_image_ids']} chunked_prefill={chunked} "
            f"generated={n_gen}")
        return text, info

    def run(self, kind, spec, pages, prompt_text, fused, max_tokens=None, *, follow_up=None):
        if follow_up is not None:
            if fused or len(pages) != 1 or self.ids_only:
                raise ValueError("A follow-up needs one first page and generation on both turns.")
            max_tokens = max_tokens or 8192
            first, first_info = self.one(kind, spec, pages, prompt_text, max_tokens, False)
            # Explicit image parts tell mlx-vlm 0.8.0 to place one image on each
            # user message. The images themselves are passed in transcript order.
            user = {"role": "user", "content": [
                {"type": "image"}, {"type": "text", "text": prompt_text}
            ]}
            history = [user, {"role": "assistant", "content": first}, user]
            second, second_info = self.one(
                kind, spec, [*pages, follow_up], history, max_tokens, False)
            return first + FOLLOW_UP_SEPARATOR + second, [first_info, second_info]

        runs = []
        if fused:
            max_tokens = max_tokens or FUSED_MAX_TOKENS[kind]
            chunk_pages = FUSED_CHUNK_PAGES if kind == "unlimited" else len(pages)
            parts = []
            for start in range(0, len(pages), chunk_pages):
                text, info = self.one(kind, spec, pages[start:start + chunk_pages],
                                      prompt_text, max_tokens, True)
                parts.append(text)
                runs.append(info)
            return PAGE_MARKER.join(parts), runs
        max_tokens = max_tokens or 8192
        out = ""
        for i, page in enumerate(pages):
            if i > 0:
                out += f"\n\n----- page {i + 1} -----\n\n"
            text, info = self.one(kind, spec, [page], prompt_text, max_tokens, False)
            out += text
            runs.append(info)
        return out, runs


def meta_for(kind, spec, pages, prompt_text, fused, max_tokens, runs):
    import mlx_vlm
    import transformers

    repo, rev = spec
    return {
        "generator": "scripts/python-reference.py",
        "model_id": repo,
        "hf_revision": rev,
        "model_type_loaded": MODEL_TYPES[kind],
        "tokenizer": "PreTrainedTokenizerFast.from_pretrained(pack) (pack tokenizer.json)",
        "mlx_vlm_version": getattr(mlx_vlm, "__version__", "unknown"),
        "transformers_version": transformers.__version__,
        "prompt": prompt_text,
        "mode": "base (cropping=False, image_size=1024)" if fused
        else f"gundam (tile cap {TILE_CAP[kind]})",
        "fused_chunk_pages": FUSED_CHUNK_PAGES if fused and kind == "unlimited" else None,
        "no_repeat_ngram": {"n": NGRAM_SIZE, "window": NGRAM_WINDOW}
        if fused and kind == "unlimited" else None,
        "temperature": 0.0,
        "max_tokens": max_tokens or (FUSED_MAX_TOKENS[kind] if fused else 8192),
        "pages": [Path(p).name for p in pages],
        "generations": [{k: v for k, v in r.items() if k != "rendered_prompt"} for r in runs],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--manifest", default="Fixtures/MANIFEST.json")
    ap.add_argument("--name", action="append", help="manifest row(s) to regenerate (default: all)")
    ap.add_argument("--pages-root", help="parent of per-PDF page dumps (ocrduet --dump-pages)")
    ap.add_argument("--ids-only", action="store_true", help="print prompt ids; do not generate")
    ap.add_argument("--input", help="ad hoc: document path instead of manifest rows")
    ap.add_argument("--model", choices=PACKS)
    ap.add_argument("--prompt")
    ap.add_argument("--fused", action="store_true")
    ap.add_argument("--max-tokens", type=int)
    ap.add_argument("--follow-up", help="ad hoc: image for the second chat turn")
    ap.add_argument("--out", help="ad hoc: output text file")
    args = ap.parse_args()

    if args.follow_up and not args.input:
        ap.error("--follow-up requires --input")

    runner = Runner(ids_only=args.ids_only)
    if args.input:
        kind = args.model or "unlimited"
        prompt = args.prompt or (FUSED_PROMPT if args.fused else REGISTERED_PROMPT[kind])
        pages = pages_for(args.input, args.pages_root)
        t0 = time.time()
        text, runs = runner.run(kind, PACKS[kind], pages, prompt, args.fused, args.max_tokens,
                                follow_up=args.follow_up)
        log(f"done in {time.time() - t0:.1f}s, {len(text.encode())} bytes")
        if args.out and not args.ids_only:
            Path(args.out).write_text(text, encoding="utf-8")
            meta = meta_for(kind, PACKS[kind], pages, prompt, args.fused, args.max_tokens, runs)
            if args.follow_up:
                meta["follow_up"] = args.follow_up
            Path(args.out.removesuffix(".txt") + ".meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        return

    rows = json.load(open(args.manifest))["fixtures"]
    done = set()
    for row in rows:
        if args.name and row["name"] not in args.name:
            continue
        target = row.get("python")
        if not target or target in done:
            continue
        done.add(target)
        kind, fused = row["model"], row["fused"]
        spec = fixture_pack(row)
        prompt = row["prompt"] or (FUSED_PROMPT if fused else REGISTERED_PROMPT[kind])
        pages = pages_for(row["input"], args.pages_root)
        log(f"== {row['name']} -> {target}")
        t0 = time.time()
        follow_up = row.get("follow_up")
        text, runs = runner.run(kind, spec, pages, prompt, fused, args.max_tokens,
                                follow_up=follow_up)
        log(f"== {row['name']} done in {time.time() - t0:.1f}s, {len(text.encode())} bytes")
        if args.ids_only:
            continue
        Path(target).write_text(text, encoding="utf-8")
        meta = meta_for(kind, spec, pages, prompt, fused, args.max_tokens, runs)
        meta["input"] = row["input"]
        if follow_up:
            meta["follow_up"] = follow_up
        Path(target.removesuffix(".txt") + ".meta.json").write_text(
            json.dumps(meta, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
