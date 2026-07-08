"""OCR wrapper using EasyOCR."""
from __future__ import annotations

from typing import List, Tuple

import numpy as np

try:
    import easyocr
except Exception:  # pragma: no cover - easyocr may not be installed in tests
    easyocr = None


class OCRWrapper:
    """Thin wrapper around EasyOCR Reader."""

    def __init__(self, gpu: bool = False, languages: List[str] | None = None) -> None:
        self._reader = None
        self.gpu = gpu
        self.languages = languages or ["en"]

    def _init_reader(self) -> None:
        if easyocr is None:
            self._reader = None
            return
        try:
            self._reader = easyocr.Reader(self.languages, gpu=self.gpu)
        except Exception:
            self._reader = None

    def read_words(self, image: np.ndarray) -> List[str]:
        """Return individual words found in image."""
        if self._reader is None:
            self._init_reader()
        if self._reader is None:
            return []
        try:
            results = self._reader.readtext(
                image,
                detail=1,
                contrast_ths=0.05,
                adjust_contrast=0.7,
                filter_ths=0.003,
                ycenter_ths=0.5,
                height_ths=0.5,
                width_ths=0.5,
                add_margin=0.1,
                mag_ratio=1.5,
            )
            return [r[1] for r in results]
        except Exception:
            return []

    def read_text(self, image: np.ndarray) -> str:
        """Return concatenated text found in image."""
        words = self.read_words(image)
        return " ".join(words)
