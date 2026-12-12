"""Builds the EnergyMind full project report: report_src.html -> energymind_full_report.html/.pdf.

Fills the contents page, the benchmark chart and the per-class table, prints the page with
headless Chrome, then reads the PDF back to put the real page numbers into the contents and
prints it again.

    python docs/report/build_report.py [--preview DIR]
"""

from __future__ import annotations

import argparse
import html
import re
import subprocess
import sys
from pathlib import Path

import fitz  # PyMuPDF

HERE = Path(__file__).resolve().parent
SRC = HERE / "report_src.html"
OUT_HTML = HERE / "energymind_full_report.html"
OUT_PDF = HERE / "energymind_full_report.pdf"
CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
]

# 25-class macro-F1 on test_spatial, from reports/benchmark_v5 (feat/benchmark-models).
BENCH = [
    ("GRU", 0.9774, "o"), ("XGBoost, same budget", 0.9772, "r"), ("TCN", 0.9765, "o"),
    ("Random forest", 0.9750, "o"), ("scikit-learn HistGB", 0.9739, "o"), ("XGBoost, deployed", 0.9714, "d"),
    ("CatBoost", 0.9680, "o"), ("Extra trees", 0.9652, "o"), ("LightGBM", 0.9641, "o"), ("MLP", 0.9507, "o"),
    ("MiniRocket", 0.9449, "o"), ("Logistic regression", 0.9352, "o"), ("Decision tree", 0.9187, "o"),
    ("Physics rules", 0.8996, "o"), ("KNN", 0.8786, "o"),
]

# Deployed v5 detector on test_spatial, from docs/energymind_v5_final_reference.html.
CLASSES = [
    ("meter_drift", "Data quality", 78.67, 89.36, 83.67, "89.1%", "9 min"),
    ("constant_bias", "Data quality", 87.74, 94.80, 91.13, "88.4%", "1 min"),
    ("energy_power_mismatch", "Data quality", 87.56, 99.59, 93.19, "92.7%", "1 min"),
    ("normal_export_q3", "Normal", 96.72, 91.01, 93.78, "—", "—"),
    ("normal_export_q2", "Normal", 98.28, 90.46, 94.21, "—", "—"),
    ("tamper_magnetic", "Falsification", 98.37, 95.72, 97.03, "98.6%", "1 min"),
    ("tamper_top_cover", "Falsification", 99.94, 95.96, 97.91, "100.0%", "1 min"),
    ("tamper_terminal_cover", "Falsification", 99.92, 96.09, 97.97, "99.5%", "1 min"),
    ("normal_capacitive_q4", "Normal", 98.92, 99.61, 99.27, "—", "—"),
    ("overvoltage", "Grid event", 99.94, 98.76, 99.35, "100.0%", "1 min"),
    ("neutral_disturbance", "Falsification", 99.25, 99.64, 99.44, "100.0%", "1 min"),
    ("normal", "Normal", 99.66, 99.67, 99.66, "—", "—"),
    ("tamper_phase_neutral_swap", "Falsification", 99.93, 99.51, 99.72, "100.0%", "1 min"),
    ("neutral_current_imbalance", "Equipment fault", 99.84, 99.96, 99.90, "98.7%", "1 min"),
    ("overcurrent", "Equipment fault", 99.95, 99.87, 99.91, "100.0%", "1 min"),
    ("tamper_io_swap", "Falsification", 99.90, 99.97, 99.93, "100.0%", "1 min"),
    ("tamper_multiple", "Falsification", 100.00, 99.99, 99.99, "100.0%", "1 min"),
    ("device_fault", "Equipment fault", 100.00, 100.00, 100.00, "100.0%", "1 min"),
    ("dropout", "Data quality", 100.00, 100.00, 100.00, "100.0%", "1 min"),
    ("frequency_deviation", "Grid event", 100.00, 100.00, 100.00, "100.0%", "1 min"),
    ("missing_data", "Data quality", 100.00, 100.00, 100.00, "98.5%", "1 min"),
    ("poor_power_factor", "Equipment fault", 100.00, 100.00, 100.00, "99.5%", "1 min"),
    ("power_cut", "Grid event", 100.00, 100.00, 100.00, "100.0%", "1 min"),
    ("random_corruption", "Data quality", 100.00, 100.00, 100.00, "100.0%", "1 min"),
    ("undervoltage", "Grid event", 100.00, 100.00, 100.00, "100.0%", "1 min"),
]


def bench_chart() -> str:
    lo, hi = 0.86, 0.98
    left, right, top, row = 190, 900, 16, 26
    width = right - left
    h = top + row * len(BENCH) + 40
    x = lambda v: left + (v - lo) / (hi - lo) * width  # noqa: E731
    fill = {"d": "#0d4f6c", "r": "#1f7a8c", "o": "#b9c4ce"}
    out = [f'<svg viewBox="0 0 1000 {h}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Arial, sans-serif">']
    for i in range(7):
        v = lo + i * 0.02
        out.append(f'<line x1="{x(v):.1f}" y1="{top - 6}" x2="{x(v):.1f}" y2="{top + row * len(BENCH)}" stroke="#e3e8ec"/>')
        out.append(f'<text x="{x(v):.1f}" y="{top + row * len(BENCH) + 18}" font-size="12" fill="#5b6673" text-anchor="middle">{v:.2f}</text>')
    for i, (name, v, kind) in enumerate(BENCH):
        y = top + i * row
        weight = "700" if kind != "o" else "400"
        out.append(f'<text x="{left - 10}" y="{y + 16}" font-size="13" font-weight="{weight}" fill="#1b2430" text-anchor="end">{html.escape(name)}</text>')
        out.append(f'<rect x="{left}" y="{y + 4}" width="{x(v) - left:.1f}" height="17" rx="2" fill="{fill[kind]}"/>')
        out.append(f'<text x="{x(v) + 6:.1f}" y="{y + 17}" font-size="12" fill="#1b2430">{v:.4f}</text>')
    out.append(f'<text x="{left + width / 2}" y="{h - 2}" font-size="12.5" fill="#5b6673" text-anchor="middle">25-class macro-F1 on unseen segments (axis starts at 0.86)</text>')
    out.append("</svg>")
    return "\n".join(out)


def class_rows() -> str:
    rows = []
    for c, g, r, p, f, ep, d in CLASSES:
        rows.append(f"<tr><td><code>{c}</code></td><td>{g}</td><td class='n'>{r:.2f}%</td><td class='n'>{p:.2f}%</td>"
                    f"<td class='n'>{f:.2f}%</td><td class='n'>{ep}</td><td class='n'>{d}</td></tr>")
    return "\n".join(rows)


def headings(src: str):
    """(level, id, number, title) for every numbered chapter and section."""
    found = []
    for m in re.finditer(r'<h([23])[^>]*id="([^"]+)"[^>]*>(.*?)</h\1>', src, re.S):
        level, hid, inner = int(m.group(1)), m.group(2), m.group(3)
        num_m = re.search(r'<span class="num">([^<]+)</span>', inner)
        title = re.sub(r"<[^>]+>", "", re.sub(r'<span class="num">[^<]+</span>', "", inner)).strip()
        found.append((level, hid, num_m.group(1) if num_m else "", html.unescape(title)))
    return found


def toc(entries, pages) -> str:
    out = []
    for level, hid, num, title in entries:
        if hid == "s-exec":
            continue
        cls = "l1" if level == 2 else "l2"
        out.append(f'<li class="{cls}"><span class="no">{num}</span><span>{html.escape(title)}</span>'
                   f'<span class="dots"></span><span class="pg">{pages.get(hid, "")}</span></li>')
    return "\n".join(out)


def chrome() -> Path:
    for c in CHROME_CANDIDATES:
        if c.exists():
            return c
    sys.exit("Chrome or Edge not found")


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    subprocess.run([str(chrome()), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--run-all-compositor-stages-before-draw", f"--print-to-pdf={pdf_path}",
                    html_path.as_uri()], check=True, capture_output=True, timeout=180)


def find_pages(pdf_path: Path, entries) -> dict:
    """Page number of each heading: first page (after the contents) whose text has the numbered title."""
    doc = fitz.open(pdf_path)
    texts = [" ".join(page.get_text().split()) for page in doc]
    # Skip the front matter: the body starts after the page holding the last contents entry.
    last_title = entries[-1][3]
    toc_end = next((i for i, t in enumerate(texts) if last_title in t), 2)
    pages, start = {}, toc_end + 1
    for level, hid, num, title in entries:
        if hid == "s-exec":
            continue
        needle = " ".join(f"{num} {title}".split()) if num else title
        for i in range(start, len(texts)):
            if needle in texts[i] or (not num and title in texts[i]):
                pages[hid] = i + 1
                start = i
                break
    return pages


def build(preview: Path | None) -> None:
    src = SRC.read_text(encoding="utf-8")
    src = src.replace("{{BENCH_CHART}}", bench_chart()).replace("{{CLASS_ROWS}}", class_rows())
    entries = headings(src)
    pages: dict = {}
    for _ in range(2):  # second pass uses the page numbers found by the first
        OUT_HTML.write_text(src.replace("{{TOC}}", toc(entries, pages)), encoding="utf-8")
        print_pdf(OUT_HTML, OUT_PDF)
        pages = find_pages(OUT_PDF, entries)
    missing = [hid for _, hid, _, _ in entries if hid != "s-exec" and hid not in pages]
    doc = fitz.open(OUT_PDF)
    print(f"{OUT_PDF} — {doc.page_count} pages; headings not located: {missing or 'none'}")
    if preview:
        preview.mkdir(parents=True, exist_ok=True)
        for i, page in enumerate(doc):
            page.get_pixmap(dpi=70).save(preview / f"page_{i + 1:02d}.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", type=Path, help="also write a PNG of every page to this folder")
    build(ap.parse_args().preview)
