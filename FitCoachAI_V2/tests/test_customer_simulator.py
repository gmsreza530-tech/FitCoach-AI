"""Run the isolated end-to-end customer simulator in the normal CI suite."""
import unittest

import customer_simulator


class CustomerSimulatorTests(unittest.TestCase):
    def test_synthetic_customer_journey(self):
        # The simulator owns a disposable SQLite database and synthetic IDs only.
        customer_simulator.main()


if __name__ == "__main__":
    unittest.main()
