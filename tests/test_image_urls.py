import unittest

from src.buyer.change_tracking import diff_versions
from src.image_urls import image_urls


class ImageUrlsTest(unittest.TestCase):
    def test_object_photos_become_plain_urls_in_order_without_duplicates(self):
        payload = {
            "image_url_1": "https://example.test/1.jpg",
            "images": ["https://example.test/1.jpg", {"url": "https://example.test/2.jpg"}, {"sizes": {"1024": "https://example.test/3.jpg"}}, None, ""],
            "all_property_details": {"Image 4 URL": "https://example.test/4.jpg"},
        }
        self.assertEqual(image_urls(payload), [f"https://example.test/{n}.jpg" for n in range(1, 5)])

    def test_converting_object_photos_to_urls_is_not_a_photo_change(self):
        old = {"images": [{"url": "https://example.test/1.jpg"}, {"url": "https://example.test/2.jpg"}]}
        new = {"images": ["https://example.test/1.jpg", "https://example.test/2.jpg"], "image_url_1": "https://example.test/1.jpg"}
        self.assertEqual([change for change in diff_versions(old, new) if change["field"] == "photos"], [])


if __name__ == "__main__":
    unittest.main()
