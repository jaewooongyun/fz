import os
import tempfile
import unittest

from stock.store import Store


class StoreTest(unittest.TestCase):
    def test_add_accumulates(self):
        with tempfile.TemporaryDirectory() as d:
            s = Store(os.path.join(d, "db.json"))
            s.add("pen", 2)
            s.add("pen", 3)
            self.assertEqual(s.on_hand("pen"), 5)


if __name__ == "__main__":
    unittest.main()
