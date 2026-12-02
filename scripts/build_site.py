#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (C) 2026 Abhishek Sengar

import html
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_SOURCE = REPO_ROOT / "site-src"
PAGES_SOURCE = SITE_SOURCE / "pages"
PARTIALS_SOURCE = SITE_SOURCE / "partials"
PARTIAL_PATTERN = re.compile(r"\{\{> ([a-z0-9-]+)\}\}")
STATIC_SOURCE = SITE_SOURCE / "static"
OUTPUT_DIRECTORY = REPO_ROOT
PAGES_DIRECTORY_NAME = "site"
PAGES_DIRECTORY = OUTPUT_DIRECTORY / PAGES_DIRECTORY_NAME
ROOT_PAGES = {""}

SITE_URL = "https://csslib.github.io"
NAVIGATION_SECTIONS = ["studio", "pure-charts", "learn", "docs", "about"]
CURRENT_PAGE_ATTRIBUTE = ' aria-current="page"'
NOINDEX_META = '\n  <meta name="robots" content="noindex" />'
SITEMAP_PRIORITY_BY_DEPTH = {0: "1.0", 1: "0.9", 2: "0.8"}
DEFAULT_SITEMAP_PRIORITY = "0.7"


def build_site():
    manifest = json.loads((SITE_SOURCE / "pages.json").read_text())
    layout = (SITE_SOURCE / "layout.html").read_text()
    pages = manifest["pages"]
    refuse_pages_outside_site_directory(pages)
    reset_pages_directory()
    for page in pages:
        write_page(page["path"], render_page(layout, page, read_page_body(page)))
    error_pages = manifest.get("error_pages", [])
    for page in error_pages:
        write_error_page(page["path"], render_page(layout, page, read_page_body(page), is_indexable=False))
    write_sitemap(pages + manifest.get("static_pages", []))
    write_robots()
    print(f"built {len(pages)} pages and {len(error_pages)} error pages: "
          f"index.html and error pages at the root, the rest in {PAGES_DIRECTORY_NAME}/")


def refuse_pages_outside_site_directory(pages):
    misplaced = [page["path"] for page in pages
                 if page["path"] not in ROOT_PAGES and not page["path"].startswith(f"{PAGES_DIRECTORY_NAME}/")]
    if misplaced:
        raise SystemExit(f"pages must live under {PAGES_DIRECTORY_NAME}/: {', '.join(misplaced)}")


def reset_pages_directory():
    if PAGES_DIRECTORY.exists():
        shutil.rmtree(PAGES_DIRECTORY)
    shutil.copytree(STATIC_SOURCE, PAGES_DIRECTORY, ignore=shutil.ignore_patterns(".DS_Store"))
    (OUTPUT_DIRECTORY / ".nojekyll").write_text("")


def read_page_body(page):
    body = (PAGES_SOURCE / f"{page['source']}.html").read_text()
    return PARTIAL_PATTERN.sub(lambda match: read_partial(match.group(1), page["path"]), body)


def read_partial(name, current_path):
    partial = (PARTIALS_SOURCE / f"{name}.html").read_text()
    current_href = f'href="/{current_path}"'
    return partial.replace(current_href, current_href + CURRENT_PAGE_ATTRIBUTE)


def render_page(layout, page, body, is_indexable=True):
    replacements = {
        "title": html.escape(page["title"]),
        "description": html.escape(page["description"]),
        "robots": "" if is_indexable else NOINDEX_META,
        "canonical": absolute_url(page["path"]),
        "og_type": page.get("og_type", "website"),
        "stylesheets": render_stylesheets(page.get("stylesheets", [])),
        "structured_data": render_structured_data(page.get("structured_data")),
        "main_class": render_main_class(page.get("main_class")),
        "content": body,
        "body_scripts": render_body_scripts(page.get("body_scripts", [])),
        "year": str(date.today().year),
    }
    replacements.update(render_navigation_state(page.get("section")))
    rendered = layout
    for key, value in replacements.items():
        rendered = rendered.replace("{{" + key + "}}", value)
    return rendered


def absolute_url(path):
    return f"{SITE_URL}/{path}"


def render_stylesheets(stylesheets):
    return "\n".join(f'  <link rel="stylesheet" href="{html.escape(href)}" />' for href in stylesheets)


def render_structured_data(structured_data):
    if not structured_data:
        return ""
    payload = json.dumps(structured_data, indent=2, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{payload}\n  </script>'


def render_main_class(main_class):
    return f' class="{html.escape(main_class)}"' if main_class else ""


def render_body_scripts(scripts):
    return "".join(f'\n  <script src="{html.escape(src)}" defer></script>' for src in scripts)


def render_navigation_state(current_section):
    return {
        f"current_{section}": CURRENT_PAGE_ATTRIBUTE if section == current_section else ""
        for section in NAVIGATION_SECTIONS
    }


def write_page(path, rendered):
    target = OUTPUT_DIRECTORY / path / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered)


def write_error_page(path, rendered):
    (OUTPUT_DIRECTORY / path).write_text(rendered)


def write_sitemap(pages):
    sources = {page["path"]: sitemap_source(page) for page in pages}
    last_modified = source_dates(sources.values())
    entries = "".join(
        f"  <url>\n    <loc>{absolute_url(page['path'])}</loc>\n"
        f"    <lastmod>{last_modified[sources[page['path']]]}</lastmod>\n"
        f"    <priority>{sitemap_priority(page['path'])}</priority>\n  </url>\n"
        for page in sorted(pages, key=lambda page: page["path"])
    )
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n'
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + entries + "</urlset>\n")
    (OUTPUT_DIRECTORY / "sitemap.xml").write_text(sitemap)


def sitemap_source(page):
    if "source" in page:
        return (PAGES_SOURCE / f"{page['source']}.html").resolve()
    return (STATIC_SOURCE / page["path"].removeprefix(f"{PAGES_DIRECTORY_NAME}/") / "index.html").resolve()


def sitemap_priority(path):
    depth = len(path.removeprefix(PAGES_DIRECTORY_NAME).strip("/").split("/")) if path else 0
    return SITEMAP_PRIORITY_BY_DEPTH.get(depth, DEFAULT_SITEMAP_PRIORITY)


def source_dates(sources):
    today = date.today().isoformat()
    changed = uncommitted_files()
    return {source: today if source in changed else last_commit_date(source) or today for source in sources}


def uncommitted_files():
    result = run_git(["status", "--porcelain", "--untracked-files=all", "--", str(SITE_SOURCE)])
    if result is None:
        return set()
    return {(REPO_ROOT / line[3:].split(" -> ")[-1].strip('"')).resolve() for line in result.splitlines() if line}


def last_commit_date(source):
    return run_git(["log", "-1", "--format=%cs", "--", str(source)])


def run_git(arguments):
    try:
        result = subprocess.run(["git", *arguments], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip() or None


def write_robots():
    (OUTPUT_DIRECTORY / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n")


if __name__ == "__main__":
    build_site()
