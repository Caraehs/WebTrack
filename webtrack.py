
"""
WebTrack: Monitor websites and track structured data changes.

This program fetches website content, extracts selected information,
detects meaningful changes, and stores historical records.

The initial version focuses on tracking product prices and availability.
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import hashlib
import json
import pathlib
import re
import sys
import yaml
from html.parser import HTMLParser
import os
from urllib.parse import urlparse

# ---------------------------------------------------------------- configuration

HERE = pathlib.Path(__file__).parent

FETCH_TIMEOUT = 20

USER_AGENT = "Mozilla/5.0 (compatible; WebTrack/1.0)"


ARCHIVE = HERE / "archive"

LOG_DIR = HERE / "logs"

LOG_FILE = LOG_DIR / "webtrack.log"

def load_sources(path: pathlib.Path = HERE / "sources.yml") -> list[dict]:
    with path.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}

    if not isinstance(config, dict):
        raise ValueError("Invalid sources configuration.")

    sources = config.get("sources", [])

    if not isinstance(sources, list):
        raise ValueError("'sources' must be a list.")

    names = set()

    for index, source in enumerate(sources, start=1):

        if not isinstance(source, dict):
            raise ValueError(
                f"Invalid source at position {index}."
            )

        # Validate source name
        name = source.get("name")

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"Source {index} must have a valid 'name'."
            )

        name = name.strip()

        # Check duplicate names
        normalized_name = slugify(name)

        if normalized_name in names:
            raise ValueError(
                f"Duplicate source name: {name}"
            )

        names.add(normalized_name)

        # Validate URL
        url = source.get("url")

        if not isinstance(url, str) or not url.strip():
            raise ValueError(
                f"Source {index} must have a valid 'url'."
            )

        url = url.strip()
        parsed_url = urlparse(url)

        if (
            parsed_url.scheme not in ("http", "https")
            or not parsed_url.netloc
        ):
            raise ValueError(
                f"Source {index} has an invalid URL: {url}"
            )

        # Validate enabled
        enabled = source.get("enabled", True)

        if not isinstance(enabled, bool):
            raise ValueError(
                f"Source {index} has an invalid 'enabled' value."
            )

        # Store cleaned values
        source["name"] = name
        source["url"] = url

    return sources


# ---------------------------------------------------------------- fetching

def fetch(url: str) -> str:
    import requests

    try:
        response = requests.get(
            url,
            timeout=FETCH_TIMEOUT,
            headers={"User-Agent": USER_AGENT},
        )

        response.raise_for_status()

        return response.text

    except requests.exceptions.Timeout as error:
        raise RuntimeError(
            f"Request timed out: {url}"
        ) from error

    except requests.exceptions.HTTPError as error:
        status = error.response.status_code

        raise RuntimeError(
            f"HTTP error {status}: {url}"
        ) from error

    except requests.exceptions.RequestException as error:
        raise RuntimeError(
            f"Could not fetch website: {url}"
        ) from error


# ---------------------------------------------------------------- extraction



class ProductExtractor(HTMLParser):
    VOID_ELEMENTS = {
        "area", "base", "br", "col", "embed",
        "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr",
    }

    def __init__(self):
        super().__init__()

        self.product = {
            "name": None,
            "price": None,
            "availability": None,
        }

        self.current_field = None
        self.tag_stack = []
        self.text_parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if self.current_field:
            if tag not in self.VOID_ELEMENTS:
                self.tag_stack.append(tag)

            return

        class_name = (attrs.get("class") or "").lower().split()
        if tag == "h1":
            self.current_field = "name"

        elif tag in ("span", "div"):
            if any("price" in name for name in class_name):
                self.current_field = "price"

            elif any("availability" in name for name in class_name):
                self.current_field = "availability"

        if self.current_field:
            self.tag_stack = [tag]
            self.text_parts = []

    def handle_data(self, data):
        if self.current_field:
            value = data.strip()

            if value:
                self.text_parts.append(value)

    def handle_endtag(self, tag):
        if not self.current_field:
            return

        if tag in self.VOID_ELEMENTS:
            return

        if tag not in self.tag_stack:
            return

        index = len(self.tag_stack) - 1 - self.tag_stack[::-1].index(tag)

        del self.tag_stack[index:]

        if not self.tag_stack:
            value = " ".join(self.text_parts)

            if value:
                self.product[self.current_field] = value

            self.current_field = None
            self.text_parts = []

def extract_product(html: str) -> dict:
    parser = ProductExtractor()
    parser.feed(html)

    return parser.product

def normalize_product(product: dict) -> dict:
    normalized = {}

    for field, value in product.items():
        if isinstance(value, str):
            normalized[field] = " ".join(value.split())
        else:
            normalized[field] = value

    return normalized

# ---------------------------------------------------------------- scraping

def scrape_product(url: str) -> dict:
    html = fetch(url)

    product = extract_product(html)

    product = normalize_product(product)

    validate_product(product)

    return product

def validate_product(product: dict) -> None:
    required_fields = ("name", "price", "availability")

    missing_fields = [
        field
        for field in required_fields
        if not isinstance(product.get(field), str)
        or not product[field].strip()
    ]

    if missing_fields:
        fields = ", ".join(missing_fields)

        raise RuntimeError(
            f"Product extraction incomplete. Missing fields: {fields}"
        )


# ---------------------------------------------------------------- archive

def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

    return slug or hashlib.sha256(name.encode()).hexdigest()[:12]


def source_dir(archive: pathlib.Path, source_name: str) -> pathlib.Path:
    return archive / slugify(source_name)

def versions(archive: pathlib.Path, source_name: str) -> list[pathlib.Path]:
    directory = source_dir(archive, source_name)

    if not directory.exists():
        return []

    files = [
        path
        for path in directory.iterdir()
        if path.suffix == ".json"
    ]

    def version_sort_key(path: pathlib.Path):
        match = re.match(
            r"^(.*?)(?:-(\d+))?$",
            path.stem,
        )

        timestamp = match.group(1)
        sequence = int(match.group(2) or 1)

        return timestamp, sequence

    return sorted(files, key=version_sort_key)


def read_version(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime(
        "%Y-%m-%dT%H-%M-%SZ"
    )


def write_version(
    archive: pathlib.Path,
    source: dict,
    product: dict,
) -> pathlib.Path:

    directory = source_dir(archive, source["name"])
    directory.mkdir(parents=True, exist_ok=True)

    base = stamp()
    path = directory / f"{base}.json"

    sequence = 2

    while path.exists():
        path = directory / f"{base}-{sequence}.json"
        sequence += 1

    payload = {
        "name": source["name"],
        "url": source["url"],
        "fetched_at": dt.datetime.now(
            dt.timezone.utc
        ).isoformat(timespec="seconds"),
        "product": product,
    }

    temporary_path = path.with_suffix(".json.tmp")

    temporary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    os.replace(temporary_path, path)

    return path


# ---------------------------------------------------------------- diffing

def product_hash(product: dict) -> str:
    content = json.dumps(
        product,
        sort_keys=True,
        ensure_ascii=False,
    )

    return hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()

def build_diff(old: dict, new: dict) -> str:
    old_text = json.dumps(
        old,
        indent=2,
        ensure_ascii=False,
        sort_keys=True,
    )

    new_text = json.dumps(
        new,
        indent=2,
        ensure_ascii=False,
        sort_keys=True,
    )

    lines = difflib.unified_diff(
        old_text.splitlines(),
        new_text.splitlines(),
        fromfile="previous",
        tofile="current",
        lineterm="",
    )

    return "\n".join(lines)


def check_one(
    archive: pathlib.Path,
    source: dict,
    product: dict,
) -> dict:

    history = versions(archive, source["name"])

    if not history:
        write_version(archive, source, product)

        return {
            "status": "new",
            "name": source["name"],
            "product": product,
        }

    previous = read_version(history[-1])
    old_product = previous["product"]

    old_hash = product_hash(old_product)
    new_hash = product_hash(product)

    if old_hash == new_hash:
        return {
            "status": "unchanged",
            "name": source["name"],
            "product": product,
        }

    diff = build_diff(old_product, product)

    write_version(archive, source, product)

    return {
        "status": "changed",
        "name": source["name"],
        "product": product,
        "diff": diff,
    }


# ---------------------------------------------------------------- monitoring

def check_sources(
    sources: list[dict],
    archive: pathlib.Path = ARCHIVE,
) -> list[dict]:

    results = []

    for source in sources:
        if not source.get("enabled", True):
            continue

        try:
            product = scrape_product(source["url"])

            result = check_one(
                archive,
                source,
                product,
            )

            result["url"] = source["url"]
            results.append(result)

        except (RuntimeError, OSError, ValueError, KeyError) as error:
            results.append({
                "status": "error",
                "name": source["name"],
                "url": source["url"],
                "error": str(error),
            })

    return results


# ---------------------------------------------------------------- reporting
def log_message(message: str, level: str = "INFO") -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = dt.datetime.now(
        dt.timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S")

    entry = f"{timestamp} | {level} | {message}\n"

    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(entry)

def report_results(
    results: list[dict],
    quiet: bool = False,
) -> None:

    if quiet:
        results = [
            result for result in results
            if result["status"] != "unchanged"
        ]

    if not results:
        return

    print("\nWebTrack Report")
    print("=" * 40)

    counts = {
        "new": 0,
        "changed": 0,
        "unchanged": 0,
        "error": 0,
    }

    for result in results:
        status = result["status"]
        name = result["name"]

        counts[status] += 1

        print(f"\n[{status.upper()}] {name}")

        if status == "error":
            print(result["error"])
            continue

        product = result["product"]

        print(f"Price: {product['price']}")
        print(f"Availability: {product['availability']}")

        if status == "changed":
            print("\nChanges:")
            print(result["diff"])

    print("\n" + "=" * 40)
    print(f"New: {counts['new']}")
    print(f"Changed: {counts['changed']}")
    print(f"Unchanged: {counts['unchanged']}")
    print(f"Errors: {counts['error']}")
    print(f"Total: {len(results)}")
# ---------------------------------------------------------------- commands

def show_history(
    archive: pathlib.Path,
    sources: list[dict],
    name: str,
) -> int:

    source = next(
        (
            item for item in sources
            if item["name"].lower() == name.lower()
            or slugify(item["name"]) == slugify(name)
        ),
        None,
    )

    if source is None:
        print(f"Source not found: {name}")
        return 1

    history = versions(archive, source["name"])

    if not history:
        print(f"No archived versions for {source['name']}.")
        return 0

    print(f"\n{source['name']}")
    print(f"{len(history)} archived versions\n")

    for path in history:
        version = read_version(path)
        product = version["product"]

        print(
            f"{path.stem}   "
            f"{product.get('price')}   "
            f"{product.get('availability')}"
        )

    return 0

def show_version(
    archive: pathlib.Path,
    sources: list[dict],
    name: str,
    version_id: str | None = None,
) -> int:

    source = next(
        (
            item for item in sources
            if item["name"].lower() == name.lower()
            or slugify(item["name"]) == slugify(name)
        ),
        None,
    )

    if source is None:
        print(f"Source not found: {name}")
        return 1

    history = versions(archive, source["name"])

    if not history:
        print(f"No archived versions for {source['name']}.")
        return 0

    if version_id is None:
        path = history[-1]
    else:
        path = next(
            (
                item for item in history
                if item.stem == version_id
            ),
            None,
        )

        if path is None:
            print(f"Version not found: {version_id}")
            return 1

    version = read_version(path)
    product = version["product"]

    print(f"\n{version['name']}")
    print("=" * 40)
    print(f"URL: {version['url']}")
    print(f"Fetched at: {version['fetched_at']}")
    print(f"Version: {path.stem}")
    print("\nProduct Data")
    print("-" * 40)
    print(f"Name: {product.get('name')}")
    print(f"Price: {product.get('price')}")
    print(f"Availability: {product.get('availability')}")

    return 0

def filter_sources(
    sources: list[dict],
    name: str,
) -> list[dict]:

    matches = [
        source for source in sources
        if source["name"].lower() == name.lower()
        or slugify(source["name"]) == slugify(name)
    ]

    if not matches:
        raise ValueError(f"Source not found: {name}")

    return matches


# ---------------------------------------------------------------- cli
def main() -> int:
    parser = argparse.ArgumentParser(
        description="Monitor websites and track product changes."
    )

    parser.add_argument(
        "command",
        nargs="?",
        choices=["check"],
        default="check",
        help="Command to execute.",
    )

    parser.add_argument(
        "--config",
        type=pathlib.Path,
        default=HERE / "sources.yml",
        help="Path to the sources YAML file.",
    )

    parser.add_argument(
        "--history",
        metavar="NAME",
        help="Show archived versions of a product.",
    )

    parser.add_argument(
        "--show",
        metavar="NAME",
        help="Show the latest archived version of a product.",
    )

    parser.add_argument(
        "--version",
        metavar="VERSION_ID",
        help="Select a specific archived version.",
    )

    parser.add_argument(
        "--only",
        metavar="NAME",
        help="Check only one configured source.",
    )

    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Hide unchanged results.",
    )

    args = parser.parse_args()

    try:
        log_message("WebTrack started")

        sources = load_sources(args.config)

        if args.version and not args.show:
            raise ValueError(
                "'--version' requires '--show'."
            )

        if args.history:
            result = show_history(
                ARCHIVE,
                sources,
                args.history,
            )

        elif args.show:
            result = show_version(
                ARCHIVE,
                sources,
                args.show,
                args.version,
            )

        else:
            if args.only:
                sources = filter_sources(
                    sources,
                    args.only,
                )

            results = check_sources(sources)

            report_results(
                results,
                quiet=args.quiet,
            )
            for item in results:
                message = f"{item['name']}: {item['status']}"

                if item["status"] == "error":
                    message += f" - {item['error']}"

                log_message(
                    message,
                    level=(
                        "ERROR"
                        if item["status"] == "error"
                        else "INFO"
                    ),
                )

            result = 1 if any(
                item["status"] == "error"
                for item in results
            ) else 0

        log_message("WebTrack finished")

        return result

    except (OSError, ValueError, yaml.YAMLError, KeyError) as error:
        log_message(str(error), level="ERROR")

        print(
            f"Error: {error}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())


