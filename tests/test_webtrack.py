
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import webtrack


PROJECT_DIR = pathlib.Path(__file__).parent.parent


def read_fixture(filename: str) -> str:
    path = PROJECT_DIR / filename
    return path.read_text(encoding="utf-8")


class ExtractionTests(unittest.TestCase):

    def test_extract_simple_html(self):
        html = read_fixture("sample.html")

        product = webtrack.extract_product(html)

        self.assertEqual(
            product["name"],
            "Wireless Headphones",
        )

        self.assertEqual(
            product["price"],
            "$70.99",
        )

        self.assertEqual(
            product["availability"],
            "In Stock",
        )

    def test_extract_nested_html(self):
        html = read_fixture("sample_nested.html")

        product = webtrack.extract_product(html)

        self.assertEqual(
            product["name"],
            "Wireless Headphones",
        )

        self.assertEqual(
            product["price"],
            "$79.99",
        )

        self.assertEqual(
            product["availability"],
            "In Stock",
        )

    def test_extract_html_with_empty_class_attribute(self):
        html = """
        <html>
            <body>
                <div class>
                    <h1>Wireless Headphones</h1>
                    <span class="price">$79.99</span>
                    <span class="availability">In Stock</span>
                </div>
            </body>
        </html>
        """

        product = webtrack.extract_product(html)

        self.assertEqual(
            product["name"],
            "Wireless Headphones",
        )


    def test_normalize_product(self):
        product = {
            "name": "Wireless   Headphones",
            "price": " $79.99 ",
            "availability": "In   Stock",
        }

        result = webtrack.normalize_product(product)

        self.assertEqual(
            result["name"],
            "Wireless Headphones",
        )

        self.assertEqual(
            result["price"],
            "$79.99",
        )

        self.assertEqual(
            result["availability"],
            "In Stock",
        )

    def test_validate_product_rejects_missing_fields(self):
        product = {
            "name": "Wireless Headphones",
            "price": "$79.99",
            "availability": "",
        }

        with self.assertRaises(RuntimeError):
            webtrack.validate_product(product)

    def test_scrape_product(self):
        html = read_fixture("sample.html")

        with patch(
            "webtrack.fetch",
            return_value=html,
        ):
            product = webtrack.scrape_product(
                "https://example.com/product"
            )

        self.assertEqual(
            product["name"],
            "Wireless Headphones",
        )


class ConfigurationTests(unittest.TestCase):

    def test_load_valid_sources(self):
        config = """
sources:
  - name: Test Product
    url: https://example.com/product
    enabled: true
"""

        with tempfile.TemporaryDirectory() as temp_dir:
            path = pathlib.Path(temp_dir) / "sources.yml"
            path.write_text(config, encoding="utf-8")

            sources = webtrack.load_sources(path)

        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["name"], "Test Product")

    def test_duplicate_source_names(self):
        config = """
sources:
  - name: Wireless Headphones
    url: https://example.com/1

  - name: Wireless-Headphones
    url: https://example.com/2
"""

        with tempfile.TemporaryDirectory() as temp_dir:
            path = pathlib.Path(temp_dir) / "sources.yml"
            path.write_text(config, encoding="utf-8")

            with self.assertRaises(ValueError):
                webtrack.load_sources(path)

    def test_invalid_url(self):
        config = """
sources:
  - name: Test Product
    url: example.com/product
"""


        with tempfile.TemporaryDirectory() as temp_dir:
            path = pathlib.Path(temp_dir) / "sources.yml"
            path.write_text(config, encoding="utf-8")

            with self.assertRaises(ValueError):
                webtrack.load_sources(path)


    def test_invalid_enabled_value(self):
        config = (
            "sources:\n"
            "  - name: Test Product\n"
            "    url: https://example.com/product\n"
            '    enabled: "yes"\n'
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = pathlib.Path(temp_dir) / "sources.yml"
            path.write_text(config, encoding="utf-8")

            with self.assertRaises(ValueError):
                webtrack.load_sources(path)
                
class ArchiveTests(unittest.TestCase):

    def test_product_hash(self):
        first = {
            "name": "Headphones",
            "price": "$79.99",
        }

        second = {
            "price": "$79.99",
            "name": "Headphones",
        }

        self.assertEqual(
            webtrack.product_hash(first),
            webtrack.product_hash(second),
        )

    def test_versions_are_sorted_numerically(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            archive = pathlib.Path(temp_dir)
            directory = archive / "test-product"
            directory.mkdir()

            filenames = [
                "2026-12-16T17-00-00Z.json",
                "2026-12-16T17-00-00Z-2.json",
                "2026-12-16T17-00-00Z-10.json",
            ]

            for filename in filenames:
                (directory / filename).touch()

            result = webtrack.versions(
                archive,
                "Test Product",
            )

            self.assertEqual(
                [path.name for path in result],
                filenames,
            )

    def test_check_one_detects_changes(self):
        source = {
            "name": "Test Product",
            "url": "https://example.com/product",
        }

        first_product = {
            "name": "Test Product",
            "price": "$79.99",
            "availability": "In Stock",
        }

        changed_product = {
            "name": "Test Product",
            "price": "$69.99",
            "availability": "In Stock",
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            archive = pathlib.Path(temp_dir)

            first = webtrack.check_one(
                archive,
                source,
                first_product,
            )

            second = webtrack.check_one(
                archive,
                source,
                first_product,
            )

            third = webtrack.check_one(
                archive,
                source,
                changed_product,
            )

        self.assertEqual(first["status"], "new")
        self.assertEqual(second["status"], "unchanged")
        self.assertEqual(third["status"], "changed")

        self.assertIn("$79.99", third["diff"])
        self.assertIn("$69.99", third["diff"])


if __name__ == "__main__":
    unittest.main()
