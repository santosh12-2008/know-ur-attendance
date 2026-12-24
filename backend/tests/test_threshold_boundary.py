import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.calculations import get_percentage_color


class ThresholdBoundary(unittest.TestCase):
    def test_exactly_75_meets_the_minimum(self):
        # 75.00% needs 0 more classes, so it must not be shown as a shortage.
        self.assertEqual(get_percentage_color(75.0), "orange")

    def test_just_below_75_is_red(self):
        self.assertEqual(get_percentage_color(74.99), "red")

    def test_90_boundary(self):
        self.assertEqual(get_percentage_color(90.0), "orange")
        self.assertEqual(get_percentage_color(90.01), "green")


if __name__ == "__main__":
    unittest.main()
