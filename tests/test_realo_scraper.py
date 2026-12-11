import json
import unittest

from src.scrapers.realo_scraper import RealoScraper


class RealoScraperTest(unittest.TestCase):
    def setUp(self):
        self.scraper = RealoScraper()

    def test_build_search_url_translates_common_filters(self):
        url = self.scraper._build_search_url(
            min_price=150000,
            max_price=350000,
            min_surface=80,
            epc_scores=["A", "B"],
            postal_codes=["BE-2000", "9000"],
        )

        self.assertIn("/nl/search/te-koop/", url)
        self.assertIn("priceMin=150000", url)
        self.assertIn("priceMax=350000", url)
        self.assertIn("surfaceMin=80", url)
        self.assertIn("postalCodes=2000%2C9000", url)
        self.assertIn("energyClasses=A%2CB", url)

    def test_extract_property_urls_ignores_navigation_links(self):
        html = """
        <a href="/nl/zoeken">Search</a>
        <a href="/nl/search-history/67945833">Saved search</a>
        <a href="/nl/de-burburestraat-33-2000-antwerpen/1742930?l=393672199">Current listing</a>
        <a href="/nl/appartement/antwerpen/1234567">Apartment</a>
        <a href="https://www.realo.be/nl/huis/gent/7654321?foo=bar">House</a>
        <a href="/nl/nieuwbouwproject/ignore-me">Project</a>
        <a href="/nl/appartement/antwerpen/1234567">Duplicate</a>
        <a href="/nl/huis/mechelen/5550001?cl=111%2C222">Grouped</a>
        """

        self.assertEqual(
            self.scraper._extract_property_urls(html, self.scraper.base_url),
            [
                "https://www.realo.be/nl/de-burburestraat-33-2000-antwerpen/1742930?l=393672199",
                "https://www.realo.be/nl/appartement/antwerpen/1234567",
                "https://www.realo.be/nl/huis/gent/7654321",
                "https://www.realo.be/nl/huis/mechelen/5550001?l=111",
            ],
        )

    def test_gallery_images_reads_every_photo_from_the_data_attribute(self):
        photos = [{"src": "https://cdn.realo.be/a.jpg", "thumb": "https://cdn.realo.be/a-t.jpg"},
                  {"src": "https://cdn.realo.be/b.jpg"}, {"src": "https://cdn.realo.be/a.jpg"}]
        html = "<div data-id='componentImages' data-images='" + json.dumps(photos) + "'></div>"
        from bs4 import BeautifulSoup
        self.assertEqual(
            self.scraper._gallery_images(BeautifulSoup(html, "html.parser")),
            ["https://cdn.realo.be/a.jpg", "https://cdn.realo.be/b.jpg"],
        )

    def test_parse_property_html_reads_json_ld_listing_fields(self):
        payload = {
            "@type": "Residence",
            "name": "Bright apartment",
            "description": "A sunny home near the station.",
            "image": ["https://cdn.realo.be/image.jpg"],
            "offers": {"@type": "Offer", "price": "295000", "priceCurrency": "EUR"},
            "address": {
                "streetAddress": "Main Street 4",
                "addressLocality": "Antwerp",
                "postalCode": "2000",
            },
            "geo": {"latitude": "51.2194", "longitude": "4.4025"},
            "numberOfRooms": 2,
            "floorSize": {"value": 88, "unitText": "SQM"},
        }
        html = '<script type="application/ld+json">' + json.dumps(payload) + "</script>"

        result = self.scraper._parse_property_html(
            html, "https://www.realo.be/nl/appartement/antwerpen/1234567"
        )

        self.assertEqual(result["id"], "1234567")
        self.assertEqual(result["name"], "Bright apartment")
        self.assertEqual(result["price"], 295000)
        self.assertEqual(result["postcode"], "2000")
        self.assertEqual(result["bedrooms"], 2)
        self.assertEqual(result["surface_area"], 88)
        self.assertEqual(result["image_url_1"], "https://cdn.realo.be/image.jpg")

    def test_postcode_filter_rejects_listing_slug_outside_selection(self):
        url = "https://www.realo.be/nl/kielzoglaan-4-2050-antwerpen/6444703"
        self.assertFalse(self.scraper._url_matches_postal_codes(url, ["2000", "2018"]))
        self.assertTrue(self.scraper._url_matches_postal_codes(url, ["2050"]))


if __name__ == "__main__":
    unittest.main()


class RealoRentTest(unittest.TestCase):
    def setUp(self):
        self.scraper = RealoScraper()

    def test_rent_search_is_limited_to_the_antwerp_district(self):
        url = self.scraper._build_search_url(max_price=1500, postal_codes=["2018"], transaction_type="rent")
        self.assertIn("/nl/search/appartement/te-huur/antwerpen-2018?", url)

    def test_rent_price_comes_from_the_page_tracking_data(self):
        html = '<html><body><script>{"way":"RENT","type":"APARTMENT","price":1450,"companyId":1}</script></body></html>'
        result = self.scraper._parse_property_html(html, "https://www.realo.be/nl/x-35-2000-antwerpen/6426366?l=1233021115")
        self.assertEqual(result["price"], 1450)
