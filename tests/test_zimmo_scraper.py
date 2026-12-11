import unittest

from bs4 import BeautifulSoup

from src.scrapers.zimmo_scraper import ZimmoScraper


class TranslatorStub:
    def prepare_description(self, description):
        return {
            "translated": description,
            "detected_language": "nl",
        }


class ZimmoScraperTest(unittest.TestCase):
    def setUp(self):
        self.scraper = ZimmoScraper.__new__(ZimmoScraper)
        self.scraper.translator = TranslatorStub()

    def test_ng_state_path_keeps_gallery_images(self):
        html = """
        <script id="ng-state" type="application/json">
        {"LISTING_DETAIL_LRPIV":{"estate":{"id":"LRPIV","price":{"value":345000},
        "location":{"street":"Schulstraat","streetNumber":"17","postalCode":"2018",
        "locality":{"en":"Antwerpen"}},"floorspaceSurface":{"value":87}}}}
        </script>
        <img src="https://files.zimmo.be/backend-api/token/listings/57f1f7f2-6b86-4dac-8a08-bfe6fd87b156/images/01.jpg">
        <img src="https://files.zimmo.be/backend-api/token/listings/57f1f7f2-6b86-4dac-8a08-bfe6fd87b156/images/02.jpg">
        """

        data = self.scraper._extract_zimmo_data(
            BeautifulSoup(html, "html.parser"),
            "https://www.zimmo.be/nl/antwerpen-2018/te-koop/appartement/LRPIV",
        )

        self.assertEqual(data["images"], [
            "https://files.zimmo.be/backend-api/token/listings/57f1f7f2-6b86-4dac-8a08-bfe6fd87b156/images/01.jpg",
            "https://files.zimmo.be/backend-api/token/listings/57f1f7f2-6b86-4dac-8a08-bfe6fd87b156/images/02.jpg",
        ])
        self.assertEqual(data["image_url_1"], "https://files.zimmo.be/backend-api/token/listings/57f1f7f2-6b86-4dac-8a08-bfe6fd87b156/images/01.jpg")

    def test_reveal_contact_details_clicks_visible_actions_and_extracts_values(self):
        class ContactAction:
            def __init__(self, label, driver):
                self.text = label
                self.driver = driver
                self.clicked = False

            def is_displayed(self):
                return True

            def click(self):
                self.clicked = True
                self.driver.revealed = True

        class Driver:
            def __init__(self):
                self.revealed = False
                self.phone_action = ContactAction("Bellen", self)
                self.email_action = ContactAction("Mailen", self)

            @property
            def page_source(self):
                if self.revealed:
                    return "<main>+32 3 555 12 34 agent@example.test</main>"
                return "<main>Contacteer de aanbieder</main>"

            def find_elements(self, by, selector):
                if selector == "button, a":
                    return [self.phone_action, self.email_action]
                return []

        driver = Driver()

        result = self.scraper._reveal_contact_details(driver)

        self.assertTrue(driver.phone_action.clicked)
        self.assertTrue(driver.email_action.clicked)
        self.assertEqual(result["agent_phone"], "+32 3 555 12 34")
        self.assertEqual(result["agent_email"], "agent@example.test")
        self.assertEqual(result["contact_status"], "available")
        self.assertTrue(result["contact_scraped_at"])

    def test_reveal_contact_details_returns_unavailable_without_contact_actions(self):
        class Driver:
            page_source = "<main>Geen contactgegevens beschikbaar</main>"

            def find_elements(self, by, selector):
                return []

        result = self.scraper._reveal_contact_details(Driver())

        self.assertEqual(result["agent_phone"], "")
        self.assertEqual(result["agent_email"], "")
        self.assertEqual(result["contact_status"], "unavailable")
        self.assertIsNone(result["contact_scraped_at"])

    def test_reveal_contact_details_returns_requires_login_without_clicking(self):
        class Driver:
            page_source = "<main>Log in om contactgegevens te bekijken</main>"

            def find_elements(self, by, selector):
                return []

        result = self.scraper._reveal_contact_details(Driver())

        self.assertEqual(result["agent_phone"], "")
        self.assertEqual(result["agent_email"], "")
        self.assertEqual(result["contact_status"], "requires_login")
        self.assertIsNone(result["contact_scraped_at"])

    def test_reveal_contact_details_returns_requires_login_after_clicking(self):
        class ContactAction:
            text = "Bellen"

            def __init__(self, driver):
                self.driver = driver
                self.clicked = False

            def is_displayed(self):
                return True

            def click(self):
                self.clicked = True
                self.driver.login_required = True

        class Driver:
            def __init__(self):
                self.login_required = False
                self.contact_action = ContactAction(self)

            @property
            def page_source(self):
                if self.login_required:
                    return "<main>Log in om contactgegevens te bekijken</main>"
                return "<main>Contacteer de aanbieder</main>"

            def find_elements(self, by, selector):
                return [self.contact_action]

        driver = Driver()

        result = self.scraper._reveal_contact_details(driver)

        self.assertTrue(driver.contact_action.clicked)
        self.assertEqual(result["contact_status"], "requires_login")
        self.assertTrue(result["contact_scraped_at"])

    def test_extract_agency_details_uses_structured_provider_data(self):
        html = """
        <script id="ng-state" type="application/json">
        {"LISTING_DETAIL_LRPIV":{"estate":{"agency":{"name":"Example Realty",
        "address":{"streetAddress":"Teststraat 4","postalCode":"2000",
        "addressLocality":"Antwerpen"},"url":"https://example.test/agency"}}}}
        </script>
        """

        result = self.scraper._extract_agency_details(BeautifulSoup(html, "html.parser"))

        self.assertEqual(result["agency_name"], "Example Realty")
        self.assertEqual(result["agency_address"], "Teststraat 4, 2000 Antwerpen")
        self.assertEqual(result["agency_url"], "https://example.test/agency")


if __name__ == "__main__":
    unittest.main()


class ZimmoGalleryTest(unittest.TestCase):
    def page(self, images):
        import json
        state = {"LISTING_DETAIL_ABC12": {"files": {"images": images}}}
        return BeautifulSoup(f'<script id="ng-state" type="application/json">{json.dumps(state)}</script>'
                             '<img src="https://files.zimmo.be/x/listings/1/images/first">', "html.parser")

    def test_every_photo_comes_from_the_page_state_largest_size_first_in_order(self):
        soup = self.page([
            {"order": 2, "thumbnails": {"z-detail-328": "https://f/b-328", "z-detail-1300": "https://f/b-1300"}},
            {"order": 1, "thumbnails": {"z-detail-672": "https://f/a-672", "z-detail-1300": "https://f/a-1300"}},
            {"order": 3, "thumbnails": {"z-detail-328": "https://f/c-328"}},
            {"order": 4, "thumbnails": {}},
        ])
        self.assertEqual(ZimmoScraper._extract_zimmo_images(soup), ["https://f/a-1300", "https://f/b-1300", "https://f/c-328"])

    def test_falls_back_to_visible_images_when_the_state_has_none(self):
        self.assertEqual(ZimmoScraper._extract_zimmo_images(self.page([])), ["https://files.zimmo.be/x/listings/1/images/first"])


class ZimmoSearchUrlTest(unittest.TestCase):
    def setUp(self):
        self.scraper = ZimmoScraper.__new__(ZimmoScraper)

    def test_rent_search_filters_antwerp_by_price(self):
        url = self.scraper._build_search_url(max_price=1500, transaction_type="rent")
        self.assertEqual(url, "https://www.zimmo.be/nl/zoek/te-huur/filter?price=1500&category=HOUSE,APARTMENT&placeId=3270,3271,3272,3267")

    def test_rent_search_without_a_cap_still_covers_antwerp(self):
        url = self.scraper._build_search_url(transaction_type="rent")
        self.assertEqual(url, "https://www.zimmo.be/nl/zoek/te-huur/filter?category=HOUSE,APARTMENT&placeId=3270,3271,3272,3267")

    def test_sale_search_follows_the_configured_filters(self):
        url = self.scraper._build_sale_search_url(385000, 80, ["A", "B"])
        self.assertEqual(
            url,
            "https://www.zimmo.be/nl/zoek/te-koop/filter?price=385000&floorspaceSurface=80-"
            "&energyLabel=A,A_MINUS,B_PLUS,B,B_MINUS&category=HOUSE,APARTMENT&placeId=3270,3271,3272,3267",
        )
