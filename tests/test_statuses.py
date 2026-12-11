import re
import unittest
from pathlib import Path

from src.buyer import statuses


class StatusParityTest(unittest.TestCase):
    def test_frontend_and_backend_status_lists_match(self):
        text = Path("frontend/src/statuses.js").read_text()
        def js_list(name):
            return re.findall(r"'([^']+)'", re.search(rf"{name} = \[(.*?)\]", text).group(1))
        self.assertEqual(js_list("PIPELINE_STATUSES"), list(statuses.PIPELINE_STATUSES))
        self.assertEqual(set(js_list("LIKED_STATUSES")), set(statuses.LIKED_STATUSES))


if __name__ == "__main__":
    unittest.main()
