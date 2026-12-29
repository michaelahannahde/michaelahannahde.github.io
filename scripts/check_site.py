#!/usr/bin/env python3
"""Static checks for the micha_web portfolio, using only the Python standard library.

Why this exists: the site has no npm and no build step, and no browser is
assumed, so these checks stand in for an HTML linter and a link checker.

Checks on index.html:
  - <html lang> present, exactly one <h1>, no skipped heading levels
  - every <img> has an alt attribute
  - no inline <script>, <style> block, style attribute or on* handler
    (the Content-Security-Policy meta tag would block them)
  - a Content-Security-Policy meta tag exists
  - scripts and stylesheets load from this site only (CSP 'self')
  - every local href/src points to an existing file inside the site, and
    every #fragment points to an existing id
  - leftover [placeholders]

Modes:
  draft (default)  missing local files and placeholders are warnings
  --publish        they are errors: run this before deploying

Usage:
  python3 scripts/check_site.py
  python3 scripts/check_site.py --publish

Exit code 0 when there are no errors, 1 otherwise. Results go to stdout with
print(): this is a command-line report, not application logging.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

SITE_ROOT = Path(__file__).resolve().parent.parent
PAGE = SITE_ROOT / "index.html"
HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")
URL_ATTRIBUTES = ("href", "src")
CODE_LOADING_TAGS = ("script", "link")
EXTERNAL_SCHEMES = ("http", "https", "mailto", "tel")
CSP_HTTP_EQUIV = "content-security-policy"
EVENT_HANDLER_PREFIX = "on"
# A placeholder is text in square brackets that starts with a letter, e.g. "[Your Name]".
PLACEHOLDER_PATTERN = re.compile(r"\[[A-Za-z][^\[\]\n]{0,120}\]")
EXIT_OK = 0
EXIT_ERRORS = 1


@dataclass
class PageScan:
    """Everything the parser collects from one HTML document.

    Attributes:
        lang: Value of <html lang>, or None when missing or empty.
        headings: (level, line) for every h1-h6 in document order.
        ids: Every id attribute value on the page.
        urls: (tag, url, line) for every href and src attribute.
        images_without_alt: Lines of <img> elements without alt.
        inline_scripts: Lines of <script> elements without src.
        inline_styles: Lines of elements with a style attribute.
        event_handlers: (attribute, line) for every on* attribute.
        style_blocks: Lines of <style> elements.
        has_csp_meta: Whether a CSP meta tag was found.
    """

    lang: str | None = None
    headings: list[tuple[int, int]] = field(default_factory=list)
    ids: set[str] = field(default_factory=set)
    urls: list[tuple[str, str, int]] = field(default_factory=list)
    images_without_alt: list[int] = field(default_factory=list)
    inline_scripts: list[int] = field(default_factory=list)
    inline_styles: list[int] = field(default_factory=list)
    event_handlers: list[tuple[str, int]] = field(default_factory=list)
    style_blocks: list[int] = field(default_factory=list)
    has_csp_meta: bool = False


@dataclass
class Report:
    """Errors and warnings collected by the checks.

    Attributes:
        errors: Problems that fail the check.
        warnings: Problems reported without failing (draft mode only).
    """

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add(self, message: str, *, strict: bool) -> None:
        """Records a problem whose severity depends on the mode.

        Args:
            message: Description of the problem.
            strict: True to record it as an error, False as a warning.
        """
        (self.errors if strict else self.warnings).append(message)


class PageParser(HTMLParser):
    """Collects the facts the checks need in one pass over the document."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.scan = PageScan()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Records attributes and element facts for every start tag.

        Args:
            tag: Lower-case tag name.
            attrs: Attribute name and value pairs as given by HTMLParser.
        """
        line = self.getpos()[0]
        attributes = {name: (value or "") for name, value in attrs}
        self._record_attributes(tag, attributes, line)

        if tag == "html":
            self.scan.lang = attributes.get("lang") or None
        elif tag in HEADING_TAGS:
            self.scan.headings.append((int(tag[1]), line))
        elif tag == "img" and "alt" not in attributes:
            self.scan.images_without_alt.append(line)
        elif tag == "script" and "src" not in attributes:
            self.scan.inline_scripts.append(line)
        elif tag == "style":
            self.scan.style_blocks.append(line)
        elif tag == "meta" and attributes.get("http-equiv", "").lower() == CSP_HTTP_EQUIV:
            self.scan.has_csp_meta = True

    def _record_attributes(self, tag: str, attributes: dict[str, str], line: int) -> None:
        if "id" in attributes:
            self.scan.ids.add(attributes["id"])
        if "style" in attributes:
            self.scan.inline_styles.append(line)
        for name in attributes:
            if name.startswith(EVENT_HANDLER_PREFIX):
                self.scan.event_handlers.append((name, line))
        for name in URL_ATTRIBUTES:
            if name in attributes:
                self.scan.urls.append((tag, attributes[name], line))


def check_structure(scan: PageScan, report: Report) -> None:
    """Checks language, the single h1, heading order and image alt text.

    Args:
        scan: Facts collected from the page.
        report: Report that receives the errors.
    """
    if not scan.lang:
        report.errors.append("<html> has no lang attribute")

    h1_lines = [line for level, line in scan.headings if level == 1]
    if len(h1_lines) != 1:
        report.errors.append(f"expected exactly one <h1>, found {len(h1_lines)} at lines {h1_lines}")

    previous_level = 0
    for level, line in scan.headings:
        if level > previous_level + 1:
            report.errors.append(f"line {line}: <h{level}> skips a level after <h{previous_level}>")
        previous_level = level

    for line in scan.images_without_alt:
        report.errors.append(f"line {line}: <img> without alt attribute")


def check_csp_compatibility(scan: PageScan, report: Report) -> None:
    """Checks for content a script-src/style-src 'self' policy would block.

    Args:
        scan: Facts collected from the page.
        report: Report that receives the errors.
    """
    if not scan.has_csp_meta:
        report.errors.append("no Content-Security-Policy meta tag")
    for line in scan.inline_scripts:
        report.errors.append(f"line {line}: inline <script> is blocked by the CSP")
    for line in scan.style_blocks:
        report.errors.append(f"line {line}: <style> block is blocked by the CSP")
    for line in scan.inline_styles:
        report.errors.append(f"line {line}: style attribute is blocked by the CSP")
    for name, line in scan.event_handlers:
        report.errors.append(f"line {line}: {name} handler is blocked by the CSP")

    for tag, url, line in scan.urls:
        if tag in CODE_LOADING_TAGS and urlparse(url).scheme:
            report.errors.append(f"line {line}: <{tag}> loads {url} from another site")


def check_links(scan: PageScan, report: Report, *, publish: bool) -> None:
    """Checks that local files exist and #fragments point to ids on the page.

    Args:
        scan: Facts collected from the page.
        report: Report that receives the problems.
        publish: True to treat missing local files as errors.
    """
    for _tag, url, line in scan.urls:
        parsed = urlparse(url)
        if parsed.scheme in EXTERNAL_SCHEMES:
            continue
        if parsed.scheme:
            report.errors.append(f"line {line}: unexpected URL scheme in {url}")
            continue
        if not parsed.path:
            if parsed.fragment and parsed.fragment not in scan.ids:
                report.errors.append(f"line {line}: #{parsed.fragment} matches no id on the page")
            continue
        target = (SITE_ROOT / parsed.path).resolve()
        if SITE_ROOT not in target.parents:
            report.errors.append(f"line {line}: {url} points outside the site")
        elif not target.is_file():
            report.add(f"line {line}: {url} does not exist yet", strict=publish)


def check_placeholders(page_text: str, report: Report, *, publish: bool) -> None:
    """Reports text in [square brackets] that still waits for real content.

    Args:
        page_text: The raw HTML of the page.
        report: Report that receives the problems.
        publish: True to treat placeholders as errors.
    """
    for number, line_text in enumerate(page_text.splitlines(), start=1):
        for match in PLACEHOLDER_PATTERN.finditer(line_text):
            report.add(f"line {number}: placeholder {match.group(0)}", strict=publish)


def run_checks(publish: bool) -> Report:
    """Parses index.html and runs every check on it.

    Args:
        publish: True for the strict pre-deploy mode.

    Returns:
        The report with all errors and warnings.
    """
    page_text = PAGE.read_text(encoding="utf-8")
    parser = PageParser()
    parser.feed(page_text)
    parser.close()

    report = Report()
    check_structure(parser.scan, report)
    check_csp_compatibility(parser.scan, report)
    check_links(parser.scan, report, publish=publish)
    check_placeholders(page_text, report, publish=publish)
    return report


def main() -> int:
    """Runs the checks and prints the report.

    Returns:
        EXIT_OK when there are no errors, EXIT_ERRORS otherwise.
    """
    argument_parser = argparse.ArgumentParser(description="Static checks for the micha_web portfolio.")
    argument_parser.add_argument(
        "--publish",
        action="store_true",
        help="treat missing files and placeholders as errors (run before deploying)",
    )
    arguments = argument_parser.parse_args()

    report = run_checks(publish=arguments.publish)
    for message in report.warnings:
        print(f"WARN  {message}")
    for message in report.errors:
        print(f"ERROR {message}")

    mode = "publish" if arguments.publish else "draft"
    print(f"\n{mode} check: {len(report.errors)} errors, {len(report.warnings)} warnings")
    return EXIT_ERRORS if report.errors else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
