# WebTrack

**A lightweight website monitoring and product data tracking tool built with Python.**

WebTrack monitors product pages, extracts structured information, detects meaningful changes, and maintains a local history of product data.

It is designed to provide a simple and extensible foundation for tracking product prices and availability over time.

## Features

- **Website Fetching:** Retrieve website content using HTTP requests.
- **Product Data Extraction:** Extract product names, prices, and availability from HTML pages.
- **Data Validation:** Check extracted data for missing or invalid fields.
- **Data Normalization:** Remove insignificant whitespace differences before comparison.
- **Change Detection:** Identify new, changed, and unchanged product data using SHA-256 hashes.
- **Versioned Archive:** Store historical product snapshots as JSON files.
- **Change Reports:** Display meaningful changes using unified diffs.
- **History and Version Inspection:** Browse archived versions and inspect previous snapshots.
- **Selective Monitoring:** Check all configured sources or a single source.
- **Quiet Mode:** Hide unchanged results.
- **Logging:** Record execution results and errors.
- **Scheduled Monitoring:** Support automated execution through Windows Task Scheduler or other scheduling tools.

## Project Structure

WebTrack/
├── webtrack.py
├── sources.example.yml
├── requirements.txt
├── README.md
├── .gitignore
│
├── tests/
│   └── test_webtrack.py
│
├── sample.html
└── sample_nested.html

Generated directories such as `archive/` and `logs/`, personal configuration, and the virtual environment are excluded from version control.

## Requirements

- Python 3.11 or newer
- pip
- Internet access for monitoring public websites

## Installation

Clone the repository:

```bash
git clone https://github.com/YOUR_USERNAME/WebTrack.git
cd WebTrack
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Create your personal configuration file:

```powershell
Copy-Item sources.example.yml sources.yml
```

## Configuration

Edit `sources.yml` to define the websites you want to monitor.

Example:

```yaml
sources:
  - name: Wireless Headphones
    url: https://example.com/products/headphones
    enabled: true

  - name: Another Product
    url: https://example.com/products/another-product
    enabled: true
```

Each source supports:

| Field | Description |
|---|---|
| `name` | Unique name used to identify the source |
| `url` | HTTP or HTTPS address of the product page |
| `enabled` | Whether the source should be monitored |

Source names must be unique because they determine the archive directory.

## Usage

Run a monitoring check:

```bash
python webtrack.py check
```

Check only one configured source:

```bash
python webtrack.py --only "Wireless Headphones"
```

Hide unchanged results:

```bash
python webtrack.py check --quiet
```

Display archived history:

```bash
python webtrack.py --history "Wireless Headphones"
```

Display the latest archived version:

```bash
python webtrack.py --show "Wireless Headphones"
```

Display a specific archived version:

```bash
python webtrack.py --show "Wireless Headphones" --version "VERSION_ID"
```

Use a different configuration file:

```bash
python webtrack.py check --config sources.example.yml
```
## Testing

Run the automated test suite:

```bash
python -m unittest discover -s tests -v
```

The tests cover:

- HTML product extraction.
- Product data normalization and validation.
- YAML configuration validation.
- Product change detection.
- Archive version ordering.

## How It Works

1. **Load Sources:** Read and validate website configurations from YAML.
2. **Fetch Pages:** Retrieve HTML content from enabled websites.
3. **Extract Data:** Parse product names, prices, and availability.
4. **Normalize and Validate:** Clean whitespace and verify required fields.
5. **Compare Data:** Generate a SHA-256 hash of the extracted product data and compare it with the latest archived version.
6. **Detect Changes:** Classify each result as new, unchanged, changed, or error.
7. **Archive Changes:** Save new or changed product snapshots as JSON files.
8. **Report Results:** Display a summary and log execution details.

The first successful check creates a baseline snapshot. Subsequent checks compare new data against the latest archived version.

Unchanged data is not archived again.

## Example Output

```text
WebTrack Report
========================================

[UNCHANGED] Wireless Headphones
Price: $70.99
Availability: In Stock

[CHANGED] Another Product
Price: $49.99
Availability: In Stock

Changes:
--- previous
+++ current
@@
-  "price": "$59.99",
+  "price": "$49.99",

========================================
New: 0
Changed: 1
Unchanged: 1
Errors: 0
Total: 2
```

## Archive Structure

Each monitored source has its own directory containing timestamped JSON snapshots.

```text
archive/
└── wireless-headphones/
    ├── 2026-12-10T16-19-52Z.json
    └── 2026-12-10T16-22-00Z.json
```

Each snapshot stores:

- Source name
- Source URL
- Fetch timestamp
- Extracted product data

## Scheduling

WebTrack runs as a one-shot command and does not schedule itself.

For automated monitoring, use an external scheduler such as:

- Windows Task Scheduler
- Cron on Linux and macOS

Example Windows Task Scheduler configuration:

**Program:**

```text
C:\path\to\WebTrack\.venv\Scripts\python.exe
```

**Arguments:**

```text
webtrack.py check --quiet
```

**Start in:**

```text
C:\path\to\WebTrack
```

## Limitations

The current version is designed for relatively simple public product pages.

- JavaScript-rendered content is not supported.
- Pages requiring authentication are not supported.
- Websites with advanced bot protection may block requests.
- Product extraction currently relies on HTML tags and CSS class names.
- The current extraction schema focuses on product name, price, and availability.
- Each monitored source must have a unique name.

## Future Improvements

Potential extensions include:

- More flexible extraction rules per website.
- JavaScript-rendered page support using Playwright.
- CSV and Excel exports.
- Telegram notifications.
- Configurable monitoring intervals.
- More advanced change filtering and reporting.