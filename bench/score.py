#!/usr/bin/env python3
"""Score a completed OCR run and write its JSON report to bench/results."""

import argparse
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from hashlib import sha256 as hash_bytes
from html import unescape
import json
from math import isfinite
import os
from pathlib import Path
import re
from shutil import copytree, ignore_patterns
from statistics import mean
import subprocess
from tempfile import mkdtemp

if __package__:
    from .fetch import (
        BENCH, FOX_DIR, MPDOC_PIN, OMNIDOC_PIN, data_root, mpdoc_documents, mpdoc_source,
        page_stem, read_json, verify_sha256, write_json,
    )
    from .vendor.unlimited_ocr2.process_unlimitedOCR2 import convert as mpdoc_unlimited2
else:
    from fetch import (
        BENCH, FOX_DIR, MPDOC_PIN, OMNIDOC_PIN, data_root, mpdoc_documents, mpdoc_source,
        page_stem, read_json, verify_sha256, write_json,
    )
    from vendor.unlimited_ocr2.process_unlimitedOCR2 import convert as mpdoc_unlimited2

FOX_COUNTS = "counts.tsv"
BUCKET_STARTS = range(600, 1300, 100)
HEADER_FOOTER_SIMILARITY = 0.6
PUNCTUATION = str.maketrans("‘’‚‛“”„‟‐‑‒–—―−", "''''\"\"\"\"-------")
NOINCLUDE = re.compile(r"<noinclude>(.*?)</noinclude>", re.DOTALL | re.IGNORECASE)
TEXT_TEMPLATES = {
    "sc", "c", "larger", "asc", "xx-larger", "xxxl", "x-larger", "smaller",
    "x-smaller", "sp", "bl", "float left", "float right", "block center",
    "block left", "italic block", "l", "sic",
}
LAYOUT_TEMPLATES = {
    "gap", "nop", "rule", "wsp", "clear", "anchor", "***", "bar",
    "block center/s", "block center/e", "italic block/s", "italic block/e",
    "all small caps block/s", "all small caps block/e", "toc begin", "toc end",
    "macmillan and company roundel",
}
OMNIDOC_VERSIONS = {"omnidocbench": ("v1.6", "v1.5"), "omnidocbench-v1.0": ("v1.0",),
                    "omnidocbench-v1.5": ("v1.5",)}
OMNIDOC_CATEGORIES = ("text_block", "display_formula", "table", "reading_order")
OMNIDOC_TEDS = ("TEDS", "TEDS_structure_only")
# Unlimited-OCR model card, remove_det.
UNLIMITED_DET = re.compile(r"<\|det\|>([^<\s]+)(?:\s*\[[^\]]*\])?\s*<\|/det\|>(.*)", re.DOTALL)
OMNIDOC_FIELDS = (
    "benchmark", "model", "pack", "pack_revision", "mode", "ocrduet_commit", "engine_commit",
)
AUTHORS_SETTINGS = ("prompt", "ngramSize", "windowSize", "exemptTokenIDs", "totalLength", "tileCap")


def read_text(path):
    # Preserve the reference's line endings for Fox character scoring and token counts.
    with path.open(encoding="utf-8", newline="") as source:
        return source.read()


def fox_pages(root):
    directory = root / FOX_DIR
    pages = {}
    for entry in read_json(directory / "en_page_ocr.json"):
        image = entry.get("image") or entry.get("image_path")
        if isinstance(image, list) and len(image) == 1:
            image = image[0]
        reference = next((entry[key] for key in ("ground_truth", "text", "label", "answer")
                          if isinstance(entry.get(key), str)), None)
        turns = entry.get("conversations") or []
        if reference is None and len(turns) >= 2:
            # The official loader uses the second turn as the reference.
            reference = turns[1]["value"]
        if not isinstance(image, str) or not isinstance(reference, str):
            raise ValueError("Fox page is missing its image or ground-truth text")
        path = directory / "en_pdf_png" / Path(image).name
        if path.stem in pages:
            raise ValueError(f"Duplicate Fox page stem: {path.stem}")
        pages[path.stem] = (path, reference)
    if not pages:
        raise ValueError("Fox data has no English OCR pages")
    return dict(sorted(pages.items()))


def strip_model_markup(text):
    # DeepSeek-OCR's batch evaluator removes paired layout labels and boxes.
    text = re.sub(r"<\|ref\|>[^<]*<\|/ref\|>[ \t]*(?=<\|det\|>)", "", text)
    text = re.sub(r"<\|det\|>.*?<\|/det\|>", "", text, flags=re.DOTALL)
    return re.sub(r"<\|/?(?:ref|det)\|>|</?center>", "", text, flags=re.IGNORECASE)


def edit_distance(left, right):
    """Levenshtein distance using a bit-vector DP row for the shorter string."""
    if len(left) > len(right):
        left, right = right, left
    if not left:
        return len(right)

    masks = {}
    for index, char in enumerate(left):
        masks[char] = masks.get(char, 0) | (1 << index)

    positive, negative = ~0, 0
    last_bit = 1 << (len(left) - 1)
    distance = len(left)
    for char in right:
        matches = masks.get(char, 0)
        vertical = matches | negative
        horizontal = (((matches & positive) + positive) ^ positive) | matches
        increase = negative | ~(horizontal | positive)
        decrease = positive & horizontal
        distance += bool(increase & last_bit) - bool(decrease & last_bit)
        increase = (increase << 1) | 1
        decrease <<= 1
        positive = decrease | ~(vertical | increase)
        negative = increase & vertical
    return distance


def normalized_edit_distance(reference, output):
    return edit_distance(reference, output) / max(len(reference), len(output), 1)


def fox_metrics(reference, output):
    # English branch of https://github.com/ucaslcl/Fox/blob/main/eval_tools/eval_ocr_test.py
    # The caller swaps label and answer, so official "precision" is distinct-word recall.
    reference_words = set(reference.split())
    output_words = set(output.split())
    return {
        "precision": len(reference_words & output_words) / len(reference_words)
        if reference_words else None,
        "edit_distance": normalized_edit_distance(reference, output),
    }


def bucket(count):
    # Lower edges are inclusive; upper edges are exclusive except for 1300.
    if 600 <= count <= 1300:
        low = min(count // 100 * 100, 1200)
        return f"{low}-{low + 100}"
    return None


def fox_counts(path):
    counts = {}
    for line in read_text(path).splitlines():
        count, file = line.split("\t", 1)
        stem = Path(file).stem
        if stem in counts:
            raise ValueError(f"Duplicate Fox token count: {stem}")
        counts[stem] = int(count)
    return counts


def normalize(text):
    text = re.sub(r"(?<=\w)[-‐‑][^\S\n]*\n[ \t]*(?=\w)", "", text)
    return " ".join(text.translate(PUNCTUATION).split())


def reduce_wikitext(text, unknown):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    # Replace inner links first so nested links in image captions are consumed too.
    link = re.compile(r"\[\[([^\[\]]*)\]\]")
    while link.search(text):
        text = link.sub(
            lambda m: "" if m[1].lstrip().lower().startswith(("file:", "image:", "category:"))
            else m[1].rsplit("|", 1)[-1], text,
        )
    # Strip emphasis before templates can introduce literal apostrophes.
    text = re.sub(r"'{2,5}", "", text)

    def template(match):
        name, *args = (arg.strip() for arg in match[1].split("|"))
        name = name.lower().replace("_", " ")
        positional = [arg for arg in args if "=" not in arg]
        values = {key.strip(): value.strip() for key, value in
                  (arg.split("=", 1) for arg in args if "=" in arg)}
        first = positional[0] if positional else ""
        if name in {"hws", "hwe", "hyphenated word start", "hyphenated word end"}:
            start = name in {"hws", "hyphenated word start"}
            fragment = values.get("s" if start else "e", values.get("1", first))
            if start and fragment:
                return fragment + values.get("hyph", "" if fragment.endswith("-") else "-")
            return fragment
        if name in {"sc", "asc"}:
            # Small capitals print as capitals, and the model reads them so.
            return first.upper()
        if name in TEXT_TEMPLATES:
            return first
        if name == "font-size-x":
            return positional[1] if len(positional) > 1 else ""
        if name in {"rh", "toc row 1-dot-1"}:
            return " ".join(filter(None, positional))
        if name == "'":
            return "'"
        if name == "longdash":
            return "—"
        if name == "fqm":
            return first if positional else '"'
        if name in LAYOUT_TEMPLATES:
            return ""
        if name == "img float":
            return values.get("cap", "")
        if name in {"lps", "lpe"}:
            return values.get("hws" if name == "lps" else "hwe", "")
        if name == "overfloat image":
            items = [(int(key[4:]), value) for key, value in values.items()
                     if re.fullmatch(r"item[0-9]+", key)]
            return "\n".join(value for _, value in sorted(items) if value)
        unknown[name] += 1
        return args[-1].split("=", 1)[-1] if args else ""

    inner_template = re.compile(r"\{\{([^{}]*)\}\}")
    while inner_template.search(text):
        text = inner_template.sub(template, text)
    text = re.sub(r"<(?:br|/p)\b[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</?[a-z][^>]*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"(?m)^[ \t]*:+[ \t]*", "", text)
    return unescape(text)


@dataclass
class AlicePage:
    image: Path
    body: str
    header: str
    footer: str
    unknown_templates: Counter


def alice_page(image, wikitext):
    wikitext = re.sub(r"<!--.*?-->", "", wikitext, flags=re.DOTALL).strip()
    parts = NOINCLUDE.split(wikitext)
    header = parts[1] if len(parts) > 1 and not parts[0].strip() else ""
    footer = parts[-2] if len(parts) > 1 and not parts[-1].strip() and (
        len(parts) > 3 or parts[0].strip()
    ) else ""
    unknown = Counter()
    return AlicePage(image, *(normalize(reduce_wikitext(section, unknown))
                              for section in ("".join(parts[::2]), header, footer)), unknown)


def alice_pages(root):
    """Select validated, nonempty pages in scan order starting at Chapter I."""
    pin = read_json(BENCH / "alice-scan.json")
    if read_json(root / "source.json") != pin:
        raise ValueError("Cached Alice data does not match bench/alice-scan.json")
    pages = {}
    started = False
    for number, entry in sorted(pin["pages"].items(), key=lambda item: int(item[0])):
        if entry["level"] == 4:
            stem = page_stem(number)
            page = alice_page(root / "images" / f"{stem}.jpg",
                              read_text(root / "texts" / f"{stem}.wikitext"))
            started = started or page.body.startswith("CHAPTER I.")
            if started and page.body:
                pages[stem] = page
    return pages


def edge_similarity(line, reference):
    def comparable(text):
        return re.sub(r"\d", "#", normalize(text).casefold())

    if not reference:
        return 0.0
    return SequenceMatcher(None, comparable(reference), comparable(line), autojunk=False).ratio()


def edge_matches(line, reference):
    return edge_similarity(line, reference) >= HEADER_FOOTER_SIMILARITY


def edge_line_count(lines, reference, at_end=False):
    """How many lines at this edge are the printed header or footer: 0, 1 or 2.

    A layout-reading model may print a running header as two lines (page number, then
    title), so two lines joined are tried as well as one, and the closer match wins.
    """
    best, best_count = HEADER_FOOTER_SIMILARITY, 0
    for count in (1, 2):
        if len(lines) >= count:
            edge = lines[-count:] if at_end else lines[:count]
            similarity = edge_similarity(" ".join(edge), reference)
            if similarity > best or (count == 1 and similarity == best):
                best, best_count = similarity, count
    return best_count


def alice_metrics(page, output):
    lines = [line for line in output.splitlines() if line.strip()]
    del lines[:edge_line_count(lines, page.header)]
    del lines[len(lines) - edge_line_count(lines, page.footer, at_end=True):]
    output = normalize("\n".join(lines))
    reference_words = Counter(page.body.split())
    matched_words = reference_words & Counter(output.split())
    return {
        "word_recall": sum(matched_words.values()) / sum(reference_words.values()),
        "edit_distance": normalized_edit_distance(page.body, output),
    }


def summarize(rows, word_metric):
    summary = {"pages": len(rows)}
    for metric in (word_metric, "edit_distance"):
        values = [row[metric] for row in rows if row[metric] is not None]
        summary[metric] = mean(values) if values else None
    return summary


def score_fox(root, run_dir):
    pages = fox_pages(root)
    counts = fox_counts(root / FOX_COUNTS)
    if set(counts) != set(pages):
        raise ValueError("Fox token counts do not match the English page set")
    groups = {bucket(low): [] for low in BUCKET_STARTS}
    all_rows = []
    subset = []
    for stem, (_, reference) in pages.items():
        output = strip_model_markup(read_text(run_dir / f"{stem}.md"))
        row = fox_metrics(reference, output)
        all_rows.append(row)
        group = bucket(counts[stem])
        if group is not None:
            groups[group].append(row)
            subset.append(row)
    return {
        "all": summarize(all_rows, "precision"),
        "subset_600_1300": summarize(subset, "precision"),
        "buckets": {name: summarize(rows, "precision") for name, rows in groups.items()},
    }


def score_alice(root, run_dir):
    rows = {}
    unknown = Counter()
    for stem, page in alice_pages(root).items():
        rows[stem] = alice_metrics(page, strip_model_markup(read_text(run_dir / f"{stem}.md")))
        unknown.update(page.unknown_templates)
    return {"overall": summarize(list(rows.values()), "word_recall"), "pages": rows,
            "unknown_templates": dict(sorted(unknown.items()))}


def omnidoc_deepseek(text):
    # DeepSeek-OCR's run_dpsk_ocr_eval_batch.py: clean_formula, re_match and batch cleanup.
    def clean_formula(match):
        formula = re.sub(r"\\quad\s*\([^)]*\)", "", match[1])
        return r"\[" + formula.strip() + r"\]"

    text = re.sub(r"\\\[(.*?)\\\]", clean_formula, text)
    tags = re.findall(r"<\|ref\|>.*?<\|/ref\|><\|det\|>.*?<\|/det\|>", text, re.DOTALL)
    for tag in tags:
        text = text.replace(tag, "").replace("\n\n\n\n", "\n\n").replace("\n\n\n", "\n\n")
        text = text.replace("<center>", "").replace("</center>", "")
    return text


def omnidoc_unlimited(text):
    # Unlimited-OCR model card, remove_det. An image line leaves the current block open.
    blocks = []
    current = []
    for line in text.splitlines():
        line = line.rstrip()
        if not line:
            continue
        match = UNLIMITED_DET.match(line)
        if match:
            if match[1] == "image":
                continue
            blocks.append(current)
            content = match[2].strip()
            current = [content] if content else []
        else:
            current.append(line)
    blocks.append(current)
    return "\n\n".join("\n".join(block) for block in blocks).strip()


UNLIMITED2_BLOCK = re.compile(
    r"<BLOCK>(?P<label>[a-z_]+)(?:<LEVEL(?P<before>\d+)>)?"
    r"(?:\[[^\]]*\])?(?:<LEVEL(?P<after>\d+)>)?<FORK>", re.IGNORECASE
)


def omnidoc_unlimited2(text):
    # Single-page scored output uses the author's block grammar and keeps reading order.
    # Cross-page reconstruction belongs to the document benchmarks.
    text = text.replace("<PAGE>", "").replace("<MERGE>", "")
    blocks = list(UNLIMITED2_BLOCK.finditer(text))
    sections = [text[:blocks[0].start()].strip()] if blocks else [text.strip()]
    for index, block in enumerate(blocks):
        label = block["label"].lower().removeprefix("cross_").removeprefix("append_")
        end = blocks[index + 1].start() if index + 1 < len(blocks) else len(text)
        content = text[block.end():end].strip()
        if not content or label in {"image", "figure"}:
            continue
        if label == "title":
            level = min(6, max(1, int(block["before"] or block["after"] or 1)))
            content = f"{'#' * level} {content}"
        sections.append(content)
    return "\n\n".join(filter(None, sections))


OMNIDOC_CLEANERS = {
    "deepseek": omnidoc_deepseek,
    "deepseek-ocr-2": omnidoc_deepseek,
    "unlimited": omnidoc_unlimited,
    "unlimited-ocr-2": omnidoc_unlimited2,
}


def omnidoc_pages(ground_truth, manifest, version, metadata, run_dir):
    selected = []
    images = metadata["image_sha256"]
    sample = metadata.get("sample")
    for page in read_json(ground_truth):
        name = page["page_info"]["image_path"]
        if sample is not None and name not in images:
            continue
        output = run_dir / f"{Path(name).stem}.md"
        if not output.is_file():
            raise ValueError(f"OmniDocBench {version} missing ground-truth page output: {output.name}")
        if images.get(name) != manifest[name]:
            raise ValueError(f"OmniDocBench {version} image SHA-256 mismatch: {name}")
        selected.append((page, output))
    if not selected:
        raise ValueError(f"OmniDocBench {version} has no ground-truth pages in this run")
    score_subset = version == "v1.5" and metadata["benchmark"] == "omnidocbench"
    if sample is not None and not score_subset and len(selected) != sample:
        raise ValueError(f"OmniDocBench {version} sample includes pages outside its ground truth")
    return selected


def toolkit_config(version, ground_truth, predictions):
    metrics = {category: {"metric": ["Edit_dist"]} for category in OMNIDOC_CATEGORIES}
    dataset = {
        "dataset_name": "end2end_dataset",
        "ground_truth": {"data_path": str(ground_truth)},
        "prediction": {"data_path": str(predictions)},
        "match_method": "quick_match",
    }
    if version != "v1.0":
        metrics["table"]["metric"].insert(0, "TEDS")
    if version == "v1.6":
        workers = max(1, (os.cpu_count() or 1) // 2)
        dataset["match_workers"] = workers
        metrics["table"]["teds_workers"] = workers
    return {"end2end_eval": {"metrics": metrics, "dataset": dataset}}


def metric_number(value):
    # The toolkit can emit "NaN" or a nonfinite float for a group with no samples.
    return value if type(value) in (float, int) and isfinite(value) else None


def omnidoc_scores(version, metrics, page_groups):
    page = {category: metrics[category]["page"] for category in OMNIDOC_CATEGORIES}
    if version == "v1.0":
        # v1_0 tools/generate_result_tables.ipynb uses the page language split.
        scores = {}
        for language in ("english", "simplified_chinese"):
            edit = {category: metric_number(data.get("Edit_dist", {}).get(f"language: {language}"))
                    for category, data in page.items()}
            scores[language] = {
                **edit, "overall": mean(edit.values()) if None not in edit.values() else None,
            }
    else:
        # v1_5 tools/generate_result_tables.ipynb and main skills/scripts/parse_results.py.
        scores = {category: metric_number(metrics[category]["all"]["Edit_dist"]["ALL_page_avg"])
                  for category in OMNIDOC_CATEGORIES}
        for name in OMNIDOC_TEDS:
            value = metric_number(page["table"].get(name, {}).get("ALL"))
            scores[name] = value * 100 if value is not None else None

    groups = {}
    for category, data in page.items():
        allowed_metrics = ("Edit_dist",)
        if category == "table" and version != "v1.0":
            allowed_metrics += OMNIDOC_TEDS
        groups[category] = {
            name: {label: metric_number(value) for label, value in data[name].items()
                   if label in page_groups}
            for name in allowed_metrics if name in data
        }
    return scores, groups


def omnidoc_timeout_counts(version, metrics, log):
    if version == "v1.0":
        # v1_0 dataset/end2end_dataset.py reports each plain text matching fallback.
        with log.open(encoding="utf-8", errors="replace") as source:
            count = sum(line.startswith("Time out for plain text match of ")
                        and line.rstrip().endswith(", match_gt2pred_simple will be used.")
                        for line in source)
        return {"plain_text_match_timeout": count}
    if version == "v1.5":
        # v1_5 falls back silently in dataset/end2end_dataset.py.
        return None
    counts = metrics.get("match_debug", {}).get("text_match_fallback_counts", {})
    teds = metrics["table"].get("metric_debug", {}).get("TEDS", {})
    return {
        **{reason: metric_number(counts.get(reason))
           for reason in ("quick_match_timeout", "page_timeout")},
        "teds_timeout_cases": metric_number(teds.get("timeout_case_count")),
    }


def run_omnidoc_toolkit(toolkit, scoring, version, ground_truth, predictions):
    # All three pins write to ./result relative to cwd. Isolate the source, including
    # helpers that write logs and temporary data, and keep the installed environment.
    source = copytree(toolkit / "source", scoring / "source",
                      ignore=ignore_patterns("result", "__pycache__"))
    (source / "result").mkdir()
    config = scoring / "end2end.yaml"
    # JSON is accepted by all three pins' YAML loaders and quotes paths with no extra dependency.
    write_json(config, toolkit_config(version, ground_truth, predictions))
    log = scoring / "toolkit.log"
    env = {**os.environ, "HF_HUB_OFFLINE": "1",
           "OMNIDOCBENCH_TIMEOUT_INPUT_DIR": str(scoring / "timeout-inputs")}
    with log.open("wb") as output:
        completed = subprocess.run([str(toolkit / "venv/bin/python"), "pdf_validation.py",
                                    "--config", str(config)], cwd=source, env=env,
                                   stdout=output, stderr=subprocess.STDOUT)
    if completed.returncode != 0:
        raise ValueError(f"OmniDocBench {version} toolkit exited {completed.returncode}. See {log}")
    result = source / "result" / f"{predictions.name}_quick_match_metric_result.json"
    if not result.is_file():
        raise ValueError(f"OmniDocBench {version} produced no metric result. See {log}")
    return read_json(result), log


def score_omnidocbench(root, run_dir, metadata):
    root, run_dir = root.resolve(), run_dir.resolve()
    pins = read_json(OMNIDOC_PIN)
    fields = {key: metadata[key] for key in OMNIDOC_FIELDS}
    settings = {key: metadata["settings"][key] for key in AUTHORS_SETTINGS}
    settings["generatedOnly"] = metadata["settings"].get("generatedOnly", False)
    images = metadata["image_sha256"]
    sample = metadata.get("sample")
    if "sample" in metadata and (type(sample) is not int or sample <= 0 or sample != len(images)):
        raise ValueError("OmniDocBench sample must match the recorded image count")
    pack_name = fields["pack"].rsplit("/", 1)[-1]
    if not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9._-]*", pack_name):
        raise ValueError("Invalid OmniDocBench pack name")
    if fields["mode"] not in ("gundam", "base"):
        raise ValueError("Invalid OmniDocBench mode")
    clean = OMNIDOC_CLEANERS[fields["model"]]
    image_digest = hash_bytes(json.dumps(images, sort_keys=True, separators=(",", ":"))
                              .encode("utf-8")).hexdigest()
    for version in OMNIDOC_VERSIONS[fields["benchmark"]]:
        pin = pins[version]
        ground_truth = root / version / "OmniDocBench.json"
        verify_sha256(ground_truth, pin["ground_truth_sha256"], f"OmniDocBench {version} ground truth")
        manifest = read_json(root / version / "manifest.json")
        pages = omnidoc_pages(ground_truth, manifest, version, metadata, run_dir)
        scoring = Path(mkdtemp(prefix=f"score-{version}-", dir=run_dir))
        predictions = scoring / f"pred-{version}"
        predictions.mkdir()
        page_groups = set()
        for page, output in pages:
            (predictions / output.name).write_text(clean(read_text(output)), encoding="utf-8")
            attributes = page["page_info"].get("page_attribute", {})
            page_groups.update(f"{key}: {attributes[key]}" for key in ("data_source", "language")
                               if key in attributes)
        # Publish a complete predictions folder, and give this attempt its own immutable input.
        link = scoring / "predictions-link"
        link.symlink_to(predictions.relative_to(run_dir), target_is_directory=True)
        link.replace(run_dir / predictions.name)
        if sample is not None:
            ground_truth = scoring / ground_truth.name
            write_json(ground_truth, [page for page, _ in pages])
        metrics, log = run_omnidoc_toolkit(root / "toolkit" / version, scoring, version,
                                          ground_truth, predictions)
        scores, groups = omnidoc_scores(version, metrics, page_groups)
        report = {
            **fields, "version": version, "settings": settings,
            "toolkit_commit": pin["toolkit_commit"],
            "ground_truth_revision": pin["revision"], "ground_truth_sha256": pin["ground_truth_sha256"],
            "image_manifest_sha256": image_digest, "page_count": len(pages),
            "timeout_fallback_counts": omnidoc_timeout_counts(version, metrics, log),
            "scores": scores, "groups": groups,
        }
        name = f"omnidocbench-{version}.{fields['model']}.{pack_name}.{fields['mode']}"
        if "executable_sha256" in metadata:
            report["executable_sha256"] = metadata["executable_sha256"]
            name += f'.{metadata["executable_sha256"][:8]}'
        result = (scoring / f"{name}.sample.json" if sample is not None
                  else BENCH / "results" / f"{name}.json")
        write_json(result, report)
        print(json.dumps(report, indent=2))


MPDOC_FIELDS = {
    "Text Edit": ("text_block", "Edit_dist", "ALL_page_avg"),
    "Truncated Text Edit": ("merged_text_block", "Edit_dist", "ALL_page_avg"),
    "Table TEDS": ("table", "TEDS", "all"),
    "Truncated Table TEDS": ("merged_table", "TEDS", "all"),
    "Figure F1": ("figure", "FigureF1", "all"),
    "Read Order": ("reading_order", "Edit_dist", "ALL_page_avg"),
    "Heading TEDS": ("head", "HeadTEDS", "all"),
}
MPDOC_REF = re.compile(r"<\|ref\|>(.*?)<\|/ref\|>\s*<\|det\|>(.*?)<\|/det\|>", re.DOTALL)
MPDOC_FUSED_TOKEN = re.compile(
    r"(<\|det\|>\s*([\w-]+)\s*(\[.*?\])?\s*<\|/det\|>|<PAGE>|</?MERGE>)", re.DOTALL
)
MPDOC_BOX = re.compile(r"\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]")


def mpdoc_figure(box, page):
    coordinates = MPDOC_BOX.search(box or "")
    if coordinates:
        return f"![](page{page}_{'_'.join(coordinates.groups())}.jpg)"
    return ""


def mpdoc_join_pages(pages):
    cleaned = []
    for page, text in enumerate(pages, 1):
        def replace(ref):
            if ref[1].strip() == "image":
                return "\n\n" + mpdoc_figure(ref[2], page) + "\n\n"
            return ""

        text = MPDOC_REF.sub(replace, text).replace(r"\coloneqq", ":=").replace(r"\eqqcolon", "=:")
        cleaned.append(re.sub(r"\n{3,}", "\n\n", text).strip())
    return "\n\n".join(cleaned)


def mpdoc_unlimited(text, first_page=1):
    # An initial marker announces the first page of the model's chunk.
    text = re.sub(r"^<PAGE>\s*", "", text.lstrip())
    tokens = list(MPDOC_FUSED_TOKEN.finditer(text))
    page = first_page
    blocks = []
    current = text[:tokens[0].start()].strip() if tokens else text.strip()
    figures = []
    merging = False
    boundary = False

    for index, token in enumerate(tokens):
        marker, label, box = token.groups()
        end = tokens[index + 1].start() if index + 1 < len(tokens) else len(text)
        content = text[token.end():end].strip()
        if marker == "<PAGE>":
            page += 1
            boundary = True
        elif marker == "<MERGE>":
            merging = True
        elif marker == "</MERGE>":
            merging = False
        elif label == "image":
            figure = mpdoc_figure(box, page)
            if figure:
                figures.append(figure)
            if not merging and not boundary:
                blocks.extend([current, *figures])
                current, figures = "", []

        if not content:
            continue
        if merging:
            # Some continuations repeat the surrounding HTML table tags.
            if re.search(r"</table>\s*$", current, re.I) and re.match(r"<table\b", content, re.I):
                current = re.sub(r"(?:</tbody>\s*)?</table>\s*$", "", current, flags=re.I)
                content = re.sub(r"^<table\b[^>]*>\s*(?:<tbody>\s*)?", "", content, flags=re.I)
            separator = "" if current.endswith(">") and content.startswith("<") else " "
            current = separator.join(filter(None, (current, content)))
            merging = False
        else:
            blocks.extend([current, *figures])
            current, figures = content, []
        boundary = False
    blocks.extend([current, *figures])
    return "\n\n".join(filter(None, blocks))


def mpdoc_fused_document(text, stats, chunk_pages, *, model="unlimited"):
    # A capped chunk may omit page markers. Start the next chunk at its actual input page.
    chunks = stats["chunks"]
    if model == "unlimited-ocr-2" and len(chunks) != 1:
        raise ValueError("Unlimited-OCR-2 requires stats for one generation request")
    output = text.encode("utf-8")
    marker = b"<PAGE>"
    converted = []
    for index, chunk in enumerate(chunks):
        if index:
            if not output.startswith(marker):
                raise ValueError("Fused output is missing its chunk separator")
            output = output[len(marker):]
        size = chunk["output_bytes"]
        if type(size) is not int or not 0 <= size <= len(output):
            raise ValueError("Invalid fused chunk output byte count")
        raw = output[:size].decode("utf-8")
        if model == "unlimited-ocr-2":
            converted.append(mpdoc_unlimited2(raw))
        else:
            converted.append(mpdoc_unlimited(raw, index * chunk_pages + 1))
        output = output[size:]
    if output.strip():
        raise ValueError("Fused chunk stats do not cover the published output")
    return "\n\n".join(filter(None, converted))


def mpdoc_cut_short(stats):
    return any(chunk["generated_tokens"] >= chunk["token_cap"] for chunk in stats["chunks"])


def mpdoc_scores(raw):
    return {label: metric_number(raw.get(category, {}).get("all", {}).get(metric, {}).get(key))
            for label, (category, metric, key) in MPDOC_FIELDS.items()}


def mpdoc_probe_matches(result):
    return {
        label: sum(row.get(key, 0) for row in read_json(result / f"{category}_result.json"))
        for label, category, key in (
            ("Truncated Text Edit", "text_relation", "cross_page_tp"),
            ("Truncated Table TEDS", "table_relation", "cross_page_tp"),
            ("Figure F1", "figure", "matched_count"),
        )
    }


def run_mpdoc_toolkit(source, scoring, ground_truth, predictions, probe):
    python = source.parent / "venv/bin/python"
    local = copytree(source, scoring / "source", ignore=ignore_patterns("result", "__pycache__"))
    # The pin eagerly imports optional BLEU/METEOR and CDM code. Move those
    # imports into their callers so this environment needs neither datasets nor CDM.
    metrics_file = local / "metrics/cal_metric.py"
    metrics = read_text(metrics_file).replace("import evaluate\n", "").replace("from .cdm_metric import CDM\n", "")
    for call in ("bleu = evaluate.load", "meteor = evaluate.load"):
        metrics = metrics.replace(f"            {call}", f"            import evaluate\n            {call}")
    metrics = metrics.replace("    cal_cdm = CDM(", "    from .cdm_metric import CDM\n    cal_cdm = CDM(")
    metrics_file.write_text(metrics, encoding="utf-8")

    # Edit the actual pinned config with its own YAML loader, then use the official CLI.
    config = scoring / "end2end.yaml"
    prepare = """
import sys
import yaml

config, ground_truth, predictions, probe = sys.argv[1:]
with open("configs/end2end.yaml", encoding="utf-8") as source:
    settings = yaml.safe_load(source)
task = settings["end2end_eval"]
task["metrics"].pop("display_formula")
if probe == "True":
    for category in ("text_relation", "table_relation"):
        task["metrics"][category] = {"metric": ["Relation_F1"]}
task["dataset"]["ground_truth"]["data_path"] = ground_truth
task["dataset"]["prediction"]["data_path"] = predictions
with open(config, "w", encoding="utf-8") as output:
    yaml.safe_dump(settings, output, sort_keys=False)
"""
    log = scoring / "toolkit.log"
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "MPLBACKEND": "Agg",
           "MPLCONFIGDIR": str(scoring / "matplotlib")}
    with log.open("wb") as output:
        for args in (["-c", prepare, str(config), str(ground_truth), str(predictions), str(probe)],
                     ["pdf_validation.py", "--config", str(config)]):
            completed = subprocess.run([str(python), *args], cwd=local, env=env,
                                       stdout=output, stderr=subprocess.STDOUT)
            if completed.returncode:
                raise ValueError(f"MPDocBench toolkit exited {completed.returncode}. See {log}")
    return local / "result" / predictions.name


def score_mpdocbench(root, run, metadata, probe_docs=None):
    pin = read_json(MPDOC_PIN)
    source = mpdoc_source(root, pin)
    documents = mpdoc_documents(root, source)
    if probe_docs is not None:
        if not probe_docs:
            raise ValueError("MPDocBench probe needs document stems")
        documents = {name: documents[name] for name in dict.fromkeys(probe_docs)}
    if not documents:
        raise ValueError("MPDocBench has no complete documents to score")
    run = run.resolve()
    scoring = Path(mkdtemp(prefix="score-mpdocbench-", dir=run))
    predictions = scoring / "predictions"
    predictions.mkdir()
    fused = metadata["settings"]["generation"] == "fused"
    ground_truth = scoring / "ground-truth.json"
    cut_short = 0
    two_chunks = 0
    for name, (sample, pages) in documents.items():
        for page in pages:
            key = str(page.relative_to(root / "images"))
            verify_sha256(page, metadata["image_sha256"][key], f"MPDocBench image {key}")
        if fused:
            stats = read_json(run / f"{name}.stats.json")
            text = mpdoc_fused_document(read_text(run / f"{name}.md"), stats,
                                         metadata["settings"]["chunk_pages"], model=metadata["model"])
            cut_short += mpdoc_cut_short(stats)
            two_chunks += len(stats["chunks"]) == 2
        else:
            text = mpdoc_join_pages(read_text(run / name / f"{page.stem}.md") for page in pages)
        (predictions / f"{name}.md").write_text(text, encoding="utf-8")
    write_json(ground_truth, [sample for sample, _ in documents.values()])
    result = run_mpdoc_toolkit(source, scoring, ground_truth, predictions, probe_docs is not None)

    probe_path = run / "mpdocbench-probe.json"
    if probe_docs is not None:
        matches = mpdoc_probe_matches(result)
        report = {"model": metadata["model"], "documents_probed": len(documents),
                  "matches": matches, "unsupported": [name for name, count in matches.items() if not count]}
        write_json(probe_path, report)
    else:
        scores = mpdoc_scores(read_json(result / "metric_result.json"))
        unsupported = {key for key, value in scores.items() if value is None}
        if probe_path.is_file():
            unsupported.update(read_json(probe_path)["unsupported"])
        report = {
            **{key: metadata[key] for key in (*OMNIDOC_FIELDS, "pack_revision", "executable_sha256", "settings")},
            "toolkit_commit": pin["toolkit_commit"],
            "zip_sha256": pin["zip"]["sha256"],
            "slidevqa_revision": pin["slidevqa"]["revision"],
            "slidevqa_present": any(name.startswith("pptSlides_eng_") for name in documents),
            "documents_scored": len(documents),
            "documents_total": 420,
            "cut_short_documents": cut_short if fused else None,
            "two_chunk_documents": two_chunks if fused else None,
            "unsupported": sorted(unsupported),
            "scores": scores,
        }
        write_json(BENCH / "results" / f"{run.name}.json", report)
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", choices=("fox", "alice-scan", "omnidocbench", "mpdocbench", "mpdocbench-probe"))
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("documents", nargs="*", help="Document stems for mpdocbench-probe")
    args = parser.parse_args()
    if args.documents and args.benchmark != "mpdocbench-probe":
        parser.error("document stems are only accepted by mpdocbench-probe")
    try:
        metadata = read_json(args.run_dir / "run.json")
        if args.benchmark in ("mpdocbench", "mpdocbench-probe"):
            if metadata["benchmark"] != "mpdocbench":
                raise ValueError("Benchmark does not match run.json")
            probe = args.documents if args.benchmark == "mpdocbench-probe" else None
            score_mpdocbench(data_root() / "mpdocbench", args.run_dir, metadata, probe)
            return
        root = data_root() / args.benchmark
        if args.benchmark == "omnidocbench":
            if metadata["benchmark"] not in OMNIDOC_VERSIONS:
                raise ValueError("Benchmark does not match run.json")
            score_omnidocbench(root, args.run_dir, metadata)
            return
        if metadata["benchmark"] != args.benchmark:
            raise ValueError("Benchmark does not match run.json")
        scorer = score_fox if args.benchmark == "fox" else score_alice
        report = {**metadata, "scores": scorer(root, args.run_dir)}
        write_json(BENCH / "results" / f"{args.run_dir.resolve().name}.json", report)
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"score: {error}\n")


if __name__ == "__main__":
    main()
