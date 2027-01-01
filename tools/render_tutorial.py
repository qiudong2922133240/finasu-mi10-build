"""Render the beginner tutorial Markdown to a printable HTML and PDF.

Usage:
    python tools/render_tutorial.py
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt


ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "零基础教程.md"
HTML_OUT = ROOT / "零基础教程.html"
PDF_OUT = ROOT / "零基础教程.pdf"


CSS = r"""
@page {
  size: A4;
  margin: 15mm 13mm 16mm 13mm;
}

:root {
  --ink: #1f2937;
  --muted: #64748b;
  --accent: #0284c7;
  --accent-dark: #0c4a6e;
  --line: #cbd5e1;
}

* { box-sizing: border-box; }

html { background: #e2e8f0; }

body {
  background: #ffffff;
  color: var(--ink);
  font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif;
  font-size: 11.2pt;
  line-height: 1.72;
  margin: 0 auto;
  max-width: 980px;
  padding: 34px 46px 60px;
}

.hero {
  border-radius: 14px;
  background: linear-gradient(135deg, #082f49 0%, #0c4a6e 55%, #075985 100%);
  color: #f0f9ff;
  padding: 26px 30px 24px;
  margin-bottom: 22px;
}

.hero .kicker {
  color: #7dd3fc;
  font-size: 10.5pt;
  font-weight: 700;
  letter-spacing: 1.5px;
  margin-bottom: 6px;
}

.hero h1 {
  color: #ffffff;
  font-size: 26pt;
  line-height: 1.25;
  margin: 0 0 8px;
  padding: 0;
  border: 0;
}

.hero .meta {
  color: #bae6fd;
  font-size: 10.5pt;
  margin: 0;
}

.flow {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 16px;
}

.flow span {
  background: rgba(255, 255, 255, 0.13);
  border: 1px solid rgba(125, 211, 252, 0.42);
  border-radius: 999px;
  color: #e0f2fe;
  font-size: 9.8pt;
  padding: 4px 11px;
}

.toc {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 14px 20px 12px;
  margin: 0 0 24px;
}

.toc-title {
  color: var(--accent-dark);
  font-weight: 700;
  margin-bottom: 6px;
}

.toc ul {
  columns: 2;
  column-gap: 34px;
  list-style: none;
  margin: 0;
  padding-left: 0;
}

.toc li {
  break-inside: avoid;
  font-size: 10.2pt;
  margin: 2px 0;
}

.toc a {
  color: #0f4c81;
  text-decoration: none;
}

h1 {
  border-bottom: 3px solid var(--accent);
  color: #0f172a;
  font-size: 21pt;
  line-height: 1.35;
  margin: 30px 0 14px;
  padding-bottom: 6px;
}

h2 {
  border-bottom: 2px solid #7dd3fc;
  color: #0c4a6e;
  font-size: 16.5pt;
  line-height: 1.4;
  margin: 28px 0 10px;
  padding-bottom: 5px;
  break-after: avoid;
}

h3 {
  color: #0369a1;
  font-size: 13pt;
  margin: 20px 0 7px;
  break-after: avoid;
}

p { margin: 7px 0; }

a { color: #0369a1; }

code {
  background: #f1f5f9;
  border-radius: 3px;
  color: #9f1239;
  font-family: Consolas, "Cascadia Mono", "Microsoft YaHei", monospace;
  font-size: 9.8pt;
  padding: 1px 4px;
  word-break: break-word;
}

pre {
  background: #0f172a;
  border-radius: 7px;
  break-inside: avoid;
  color: #e2e8f0;
  font-size: 9.3pt;
  line-height: 1.52;
  margin: 10px 0 13px;
  overflow-wrap: anywhere;
  padding: 11px 14px;
  white-space: pre-wrap;
}

pre code {
  background: transparent;
  color: inherit;
  font-size: inherit;
  padding: 0;
}

blockquote {
  background: #fffbeb;
  border-left: 4px solid #f59e0b;
  border-radius: 0 6px 6px 0;
  color: #78350f;
  margin: 12px 0;
  padding: 8px 14px;
  break-inside: avoid;
}

blockquote p { margin: 3px 0; }

ul, ol {
  margin: 7px 0 10px;
  padding-left: 24px;
}

li { margin: 3px 0; }

table {
  border-collapse: collapse;
  break-inside: avoid;
  font-size: 9.9pt;
  line-height: 1.55;
  margin: 11px 0 15px;
  width: 100%;
}

th, td {
  border: 1px solid var(--line);
  padding: 6px 9px;
  text-align: left;
  vertical-align: top;
}

th {
  background: #e0f2fe;
  color: #0c4a6e;
  font-weight: 700;
}

tr:nth-child(even) td { background: #f8fafc; }

hr {
  border: 0;
  border-top: 1px solid var(--line);
  margin: 24px 0;
}

strong { color: #0f172a; }

.footer-note {
  color: var(--muted);
  font-size: 9.2pt;
  margin-top: 26px;
  text-align: center;
}

@media print {
  html { background: #ffffff; }
  body {
    max-width: none;
    padding: 0;
    font-size: 10.6pt;
    line-height: 1.62;
  }
  .hero {
    padding: 20px 24px 18px;
    margin-bottom: 16px;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  .hero h1 { font-size: 23pt; }
  .toc { break-after: page; }
  .toc, table, pre, blockquote, .flow span {
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  a { color: inherit; text-decoration: none; }
}
"""


def add_heading_ids_and_toc(body: str) -> tuple[str, str]:
    headings: list[tuple[str, str]] = []

    def replace(match: re.Match[str]) -> str:
        inner = match.group(1)
        plain = re.sub(r"<[^>]+>", "", inner)
        plain = html.unescape(plain).strip()
        heading_id = f"sec-{len(headings) + 1}"
        headings.append((heading_id, plain))
        return f'<h2 id="{heading_id}">{inner}</h2>'

    body = re.sub(r"<h2>(.*?)</h2>", replace, body, flags=re.S)
    items = "\n".join(
        f'<li><a href="#{heading_id}">{html.escape(title)}</a></li>'
        for heading_id, title in headings
    )
    toc = (
        '<nav class="toc">\n'
        '<div class="toc-title">目录 · 按顺序照着做</div>\n'
        f"<ul>\n{items}\n</ul>\n"
        "</nav>\n"
    )
    return body, toc


def build_html() -> str:
    source = SOURCE.read_text(encoding="utf-8")
    source = source.lstrip("\ufeff")
    # The hero supplies the document title; drop the Markdown's leading H1.
    source = re.sub(r"^# .*\n", "", source, count=1)

    md = MarkdownIt("commonmark", {"html": True, "linkify": True}).enable(
        ["table", "strikethrough"]
    )
    body = md.render(source)
    body, toc = add_heading_ids_and_toc(body)

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FinaSU 2.3 小米 10 零基础教程</title>
<style>{CSS}</style>
</head>
<body>
<header class="hero">
  <div class="kicker">FINASU 2.3 · XIAOMI MI 10 · UMI</div>
  <h1>零基础「照着做」教程</h1>
  <p class="meta">MIUI 14 · Android 13 · V14.0.4.0.TJBCNXM · Linux 4.19</p>
  <div class="flow">
    <span>1 登录 GitHub</span>
    <span>2 上传工程</span>
    <span>3 云端编译</span>
    <span>4 下载并打包</span>
    <span>5 fastboot 刷入</span>
    <span>6 验证 root</span>
  </div>
</header>
{toc}
<main>
{body}
</main>
<p class="footer-note">FinaSU 2.3 · Xiaomi Mi 10 · 零基础教程</p>
</body>
</html>
"""


def find_browser() -> str | None:
    candidates = [
        os.environ.get("BROWSER_PATH"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def main() -> int:
    if not SOURCE.is_file():
        print(f"Missing source: {SOURCE}", file=sys.stderr)
        return 1

    HTML_OUT.write_text(build_html(), encoding="utf-8")
    print(f"Wrote {HTML_OUT.name} ({HTML_OUT.stat().st_size} bytes)")

    browser = find_browser()
    if not browser:
        print("No Chromium-based browser found; HTML is ready for manual printing.")
        return 0

    profile = Path(tempfile.mkdtemp(prefix="finasu-print-"))
    command = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        f"--user-data-dir={profile}",
        "--no-pdf-header-footer",
        f"--print-to-pdf={PDF_OUT}",
        HTML_OUT.as_uri(),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if result.returncode != 0 or not PDF_OUT.is_file():
        print("PDF export failed.", file=sys.stderr)
        print(result.stdout[-2000:], file=sys.stderr)
        print(result.stderr[-2000:], file=sys.stderr)
        return 1

    print(f"Wrote {PDF_OUT.name} ({PDF_OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
