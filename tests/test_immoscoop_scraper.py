import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from src.scrapers.immoscoop_scraper import ImmoscoopScraper

SUGGESTIONS = {
    "2018": [{"entity": "city", "slug": "2018-antwerp", "postalCode": 2018}],
    "2140": [{"entity": "city", "slug": "2140-borgerhout", "postalCode": 2140}, {"entity": "municipality", "slug": "antwerp"}],
    "1000": [],
}


class FakeResponse:
    def __init__(self, payload, ok=True):
        self.payload, self.ok = payload, ok

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError("boom")

    def json(self):
        return self.payload


def fake_get(url, params=None, **kwargs):
    return FakeResponse(SUGGESTIONS.get(params["query"], []))


class ImmoscoopSearchUrlTest(unittest.TestCase):
    def query(self, url):
        return parse_qs(urlparse(url).query)

    @patch("src.scrapers.immoscoop_scraper.requests.get", side_effect=fake_get)
    def test_postcodes_become_the_locations_filter_the_site_understands(self, _get):
        url = ImmoscoopScraper()._build_search_url(max_price=385000, postal_codes=["BE-2018", "2140", "1000"])
        query = self.query(url)
        self.assertEqual(query["locations"], ["2018-antwerp,2140-borgerhout"])
        self.assertNotIn("postalCodes", query)
        self.assertEqual(query["maxPrice"], ["385000"])

    @patch("src.scrapers.immoscoop_scraper.requests.get", side_effect=RuntimeError("offline"))
    def test_lookup_failure_still_builds_a_search_url(self, _get):
        url = ImmoscoopScraper()._build_search_url(max_price=385000, postal_codes=["2018"])
        self.assertNotIn("locations", self.query(url))
        self.assertEqual(self.query(url)["maxPrice"], ["385000"])

    @patch("src.scrapers.immoscoop_scraper.requests.get", side_effect=fake_get)
    def test_lookups_are_cached(self, get):
        scraper = ImmoscoopScraper()
        scraper._build_search_url(postal_codes=["2018"])
        scraper._build_search_url(postal_codes=["2018"])
        self.assertEqual(get.call_count, 1)


LISTING_PAGE = """
<html><head><meta name="description" content="House for sale Ramstraat 22 2018 Antwerp, €384,000, Surface 122 m², EPC C, 3 Bedrooms, 1 Bathroom. Details."></head><body>
<script type="application/ld+json">{"@type":"Product","name":"House for sale in Antwerp with 3 bedrooms",
 "image":["https://images.test/a.jpeg","https://images.test/b.jpeg","https://images.test/c.jpeg","https://images.test/a.jpeg"],
 "offers":{"@type":"Offer","price":"384000"}}</script>
<script type="application/ld+json">{"@type":"House","address":{"streetAddress":"Ramstraat 22","addressLocality":"Antwerp","postalCode":"2018"},
 "geo":{"latitude":51.2,"longitude":4.4},"numberOfBedrooms":3}</script>
<section><h2>Description</h2><p>Een huis met veel karakter in Zurenborg.</p></section>
<dl><dt>Type of property</dt><dd>House</dd><dt>Surface</dt><dd>122 m²</dd><dt>Construction year</dt><dd>1890</dd></dl>
</body></html>
"""


class ImmoscoopListingPageTest(unittest.TestCase):
    def test_reads_the_server_rendered_listing_page_with_every_photo(self):
        from bs4 import BeautifulSoup

        scraper = ImmoscoopScraper()
        with patch.object(scraper.translator, "prepare_description", return_value={"translated": "A house with character.", "detected_language": "nl"}):
            data = scraper._extract_from_page_markup(
                BeautifulSoup(LISTING_PAGE, "html.parser"), "https://www.immoscoop.be/en/for-sale/2018-antwerp/1297633")
        self.assertEqual((data["id"], data["price"], data["postcode"], data["city"]), ("1297633", 384000.0, "2018", "Antwerp"))
        self.assertEqual((data["surface_area"], data["bedrooms"], data["bathrooms"], data["epc_score"], data["construction_year"]), (122, 3, 1, "C", 1890))
        self.assertEqual((data["latitude"], data["longitude"]), (51.2, 4.4))
        self.assertEqual(data["images"], ["https://images.test/a.jpeg", "https://images.test/b.jpeg", "https://images.test/c.jpeg"])
        self.assertIn("karakter", data["description"])
        self.assertEqual(data["description_english"], "A house with character.")
        self.assertEqual(data["property_type"], "house")
        self.assertEqual(scraper._normalize_property_data(data)["surface_area"], 122)

    def test_page_without_a_price_is_not_a_listing(self):
        from bs4 import BeautifulSoup

        self.assertIsNone(ImmoscoopScraper()._extract_from_page_markup(BeautifulSoup("<html></html>", "html.parser"), "https://www.immoscoop.be/en/for-sale/2018-antwerp/1"))


if __name__ == "__main__":
    unittest.main()
