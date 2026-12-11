import unittest

from src.buyer.listing_filter import exclusion_reasons, passes_hard_filters
from src.buyer.search_config import DEFAULT_RENT_SEARCH


def rental(**overrides):
    return {
        "transaction_type": "rent", "postcode": "2000", "property_type": "apartment",
        "price": 1000, "surface_area": 60, "bedrooms": 1, "epc_score": None, **overrides,
    }


class RentalFilterTest(unittest.TestCase):
    """The collection-time and read-time filters are one function, so these cases cover both."""

    def setUp(self):
        self.config = {**DEFAULT_RENT_SEARCH, "postcodes": ["2000"], "property_types": ["apartment"]}

    def test_listing_inside_the_search_passes(self):
        self.assertTrue(passes_hard_filters(rental(), self.config))

    def test_postcode_and_type_outside_the_search_are_excluded(self):
        self.assertFalse(passes_hard_filters(rental(postcode="9000"), self.config))
        self.assertFalse(passes_hard_filters(rental(property_type="house"), self.config))

    def test_studio_counts_as_apartment_for_rent(self):
        self.assertTrue(passes_hard_filters(rental(property_type="studio"), self.config))

    def test_price_bounds(self):
        self.assertFalse(passes_hard_filters(rental(price=1600), self.config))
        self.assertFalse(passes_hard_filters(rental(price=500), {**self.config, "min_price": 800}))

    def test_total_monthly_budget_includes_charges_only_when_reported(self):
        config = {**self.config, "max_total_monthly_cost": 1100}
        self.assertFalse(passes_hard_filters(rental(monthly_charges=200), config))
        self.assertTrue(passes_hard_filters(rental(), config))

    def test_epc_only_required_when_labels_are_selected(self):
        self.assertTrue(passes_hard_filters(rental(epc_score=None), self.config))
        config = {**self.config, "epc_labels": ["A", "B"]}
        self.assertFalse(passes_hard_filters(rental(epc_score="C"), config))
        self.assertTrue(passes_hard_filters(rental(epc_score="BE-B"[3:]), config))

    def test_missing_price_is_reported(self):
        self.assertEqual(exclusion_reasons(rental(price=None), self.config), ["missing: price"])


if __name__ == "__main__":
    unittest.main()
