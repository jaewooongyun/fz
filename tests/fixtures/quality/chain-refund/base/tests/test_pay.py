import unittest

from shop.ledger import Ledger
from shop.service import balance, pay


class PayTest(unittest.TestCase):
    def test_pay_gives_points_once(self):
        led = Ledger()
        pay(led, "r1", "o1", 10000)
        pay(led, "r1", "o1", 10000)
        self.assertEqual(balance(led), 300)
