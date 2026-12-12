#!/usr/bin/env python3
"""Render a Markdown file to PDF with the repo venv's markdown package and Chrome."""

from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

import markdown

CSS = """
@page { margin: 14mm 14mm; }
html { font-size: 10.5pt; }
body { font-family: "Liberation Serif", Georgia, serif; color: #1c1915; line-height: 1.35; max-width: 48rem; margin: 0 auto; }
h1 { font-size: 1.45rem; line-height: 1.2; margin-bottom: 0.2rem; }
h2 { font-size: 1.08rem; margin-top: 1rem; border-bottom: 1px solid #ddd; padding-bottom: 0.1rem; }
h3 { font-size: 1rem; }
code, pre { font-family: "Liberation Mono", ui-monospace, monospace; font-size: 0.86em; }
pre { background: #f6f4f0; padding: 0.6rem 0.8rem; white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; margin: 0.6rem 0 1rem; font-size: 0.92em; }
th, td { border: 1px solid #ccc; padding: 0.28rem 0.45rem; vertical-align: top; text-align: left; }
th { background: #f3f0ea; }
a { color: #1c1915; }
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("src", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    body = markdown.markdown(
        args.src.read_text(encoding="utf-8"),
        extensions=["tables", "fenced_code", "sane_lists"],
    )
    html = (
        "<!doctype html><meta charset='utf-8'>"
        f"<title>{args.src.stem}</title><style>{CSS}</style>{body}"
    )
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(html, encoding="utf-8")
        dest = args.dest.resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "google-chrome",
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={dest}",
                page.as_uri(),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
    print(f"wrote {dest} ({dest.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
