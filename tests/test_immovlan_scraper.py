import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

from src.scrapers.immovlan_scraper import ImmovlanScraper


class ImmovlanScraperTest(unittest.TestCase):
    def setUp(self):
        self.scraper = ImmovlanScraper.__new__(ImmovlanScraper)
        self.scraper.base_url = "https://immovlan.be"

    def test_build_search_url_encodes_supported_filters(self):
        with patch.object(ImmovlanScraper, "_municipal_filter", return_value=["2000", "1000"]):
            url = self.scraper._build_search_url(
                min_price=100000,
                max_price=350000,
                min_surface=80,
                epc_scores=["A", "B"],
                postal_codes=["BE-2000", "1000"],
            )

        self.assertIn("transactiontypes=for-sale", url)
        self.assertIn("minprice=100000", url)
        self.assertIn("maxprice=350000", url)
        self.assertIn("minlivablesurface=80", url)
        self.assertIn("municipals=2000%2C1000", url)
        self.assertNotIn("postalcode", url)
        self.assertNotIn("energyclasses", url)

    def test_only_postcodes_that_narrow_the_search_are_used_as_location(self):
        counts = {None: 40000, "2000": 900, "2018": 40000, "1000": 700}
        scraper = ImmovlanScraper.__new__(ImmovlanScraper)
        scraper.base_url = "https://immovlan.be"
        scraper._municipal_cache = {}
        with patch.object(scraper, "_result_count", side_effect=lambda query: counts[query.get("municipals")]):
            self.assertEqual(scraper._municipal_filter(["2000", "2018", "1000"], "for-sale"), ["2000", "1000"])
        with patch.object(scraper, "_result_count", return_value=None):
            self.assertEqual(scraper._municipal_filter(["9000"], "for-sale"), [])

    def test_extract_property_urls_reads_cards_and_deduplicates(self):
        html = """
        <a class="v3-property-card" href="/en/detail/apartment/for-sale/2000/antwerp/abc123">One</a>
        <a class="v3-property-card" href="https://immovlan.be/en/detail/house/for-sale/1000/brussels/xyz789?foo=bar">Two</a>
        <a class="v3-property-card" href="/en/detail/apartment/for-sale/2000/antwerp/abc123">Duplicate</a>
        <a href="/en/real-estate/apartment">Not a listing</a>
        """

        urls = self.scraper._extract_property_urls(html, self.scraper.base_url)

        self.assertEqual(urls, [
            "https://immovlan.be/en/detail/apartment/for-sale/2000/antwerp/abc123",
            "https://immovlan.be/en/detail/house/for-sale/1000/brussels/xyz789",
        ])

    def test_extract_data_prefers_real_estate_listing_json_ld(self):
        html = """
        <script type="application/ld+json">
        {"@type":"RealEstateListing","name":"Apartment for sale in Antwerp",
         "description":"Bright apartment", "image":["https://img/one.jpg"],
         "mainEntity":{"@type":"Apartment","address":{"streetAddress":"Main 1",
         "addressLocality":"Antwerp","postalCode":"2000"},"geo":{"latitude":51.2,
         "longitude":4.4},"floorSize":{"value":95},"numberOfBedrooms":2,
         "numberOfBathroomsTotal":1,"yearBuilt":2010},
         "offers":{"price":299000,"priceCurrency":"EUR"}}
        </script>
        """

        data = self.scraper._extract_immovlan_data(
            BeautifulSoup(html, "html.parser"),
            "https://immovlan.be/en/detail/apartment/for-sale/2000/antwerp/abc123",
        )

        self.assertEqual(data["id"], "ABC123")
        self.assertEqual(data["price"], 299000)
        self.assertEqual(data["surface_area"], 95)
        self.assertEqual(data["bedrooms"], 2)
        self.assertEqual(data["postcode"], "2000")
        self.assertEqual(data["property_type"], "apartment")
        self.assertEqual(data["image_url_1"], "https://img/one.jpg")


    def test_reads_a_listing_wrapped_in_a_json_ld_graph(self):
        import json

        graph = {"@context": "https://schema.org", "@graph": [
            {"@type": "RealEstateListing", "name": "Apartment for sale in Antwerp",
             "description": "Instapklaar. Belangrijkste kenmerken: - Terras - Energiezuinig (EPC label B) - Lift",
             "datePosted": "2026-12-11T14:24:08",
             "image": ["https://img.test/1.jpg", "https://img.test/2.jpg", "https://img.test/3.jpg"],
             "offers": {"price": 269000, "offeredBy": {"name": "Walls Vastgoedmakelaars", "url": "https://immovlan.be/en/directory/1"}},
             "mainEntity": {"@type": "Apartment", "address": {"streetAddress": "Milisstraat 69", "addressLocality": "Antwerp", "postalCode": "2018"},
                            "geo": {"latitude": 51.21, "longitude": 4.42}, "floorSize": {"value": 86}, "numberOfBedrooms": 2, "yearBuilt": 1949}},
            {"@type": "BreadcrumbList"},
        ]}
        html = f'<script type="application/ld+json">{json.dumps(graph)}</script>'
        data = self.scraper._extract_immovlan_data(BeautifulSoup(html, "html.parser"), "https://immovlan.be/en/detail/apartment/for-sale/2018/antwerp/rbx63388")

        self.assertEqual((data["price"], data["postcode"], data["surface_area"], data["bedrooms"], data["epc_score"]), (269000, "2018", 86, 2, "B"))
        self.assertEqual(data["images"], ["https://img.test/1.jpg", "https://img.test/2.jpg", "https://img.test/3.jpg"])
        self.assertEqual(data["agency_name"], "Walls Vastgoedmakelaars")
        self.assertTrue(data["outdoor_terrace"])


if __name__ == "__main__":
    unittest.main()
