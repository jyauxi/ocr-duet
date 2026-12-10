#!/usr/bin/env python3
"""Score a completed OCR run and write its JSON report to bench/results."""

import argparse
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from html import unescape
import json
from pathlib import Path
import re
from statistics import mean

if __package__:
    from .fetch import BENCH, FOX_DIR, data_root, page_stem, read_json, write_json
else:
    from fetch import BENCH, FOX_DIR, data_root, page_stem, read_json, write_json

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", choices=("fox", "alice-scan"))
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    try:
        root = data_root() / args.benchmark
        metadata = read_json(args.run_dir / "run.json")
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
