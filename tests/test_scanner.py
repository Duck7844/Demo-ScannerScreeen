import unittest
from unittest.mock import patch
import numpy as np

from scanner.scanner import Scanner


class ScannerCaptureTests(unittest.TestCase):
    def test_capture_uses_fullscreen_monitor_tuple(self) -> None:
        scanner = Scanner(keywords=["hit"], discord_sender=None)  # type: ignore[arg-type]

        class FakeSct:
            monitors = [(0, 0, 100, 100)]

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def grab(self, region):
                return np.zeros((100, 100, 3), dtype=np.uint8)

        with patch("scanner.scanner.mss.mss", return_value=FakeSct()):
            img, region = scanner._capture()

        self.assertEqual(region["left"], 0)
        self.assertEqual(region["top"], 0)
        self.assertEqual(region["width"], 100)
        self.assertEqual(region["height"], 100)
        self.assertEqual(img.shape[2], 3)


if __name__ == "__main__":
    unittest.main()
