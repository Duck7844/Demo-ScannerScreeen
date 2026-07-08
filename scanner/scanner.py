"""Screen scanner that captures, runs OCR and triggers Discord sender."""
from __future__ import annotations

import io
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Pattern

import cv2
import difflib
import mss
import numpy as np
import re

from ocr.ocr import OCRWrapper
from discord.webhook import DiscordSender
from utils.logger import get_logger
from utils.system import get_computer_name


logger = get_logger(__name__)


class Scanner:
    """Continuously capture screen, run OCR and send Discord messages when keywords match."""

    def __init__(
        self,
        keywords: List[str],
        discord_sender: DiscordSender,
        scan_area: Optional[Dict[str, int]] = None,
        scan_speed_ms: int = 500,
        cooldown_seconds: int = 10,
        ocr_wrapper: Optional[OCRWrapper] = None,
        ignore_case: bool = True,
        ignore_space: bool = True,
        skip_frames: int = 3,
    ) -> None:
        self.keywords = keywords
        self.discord = discord_sender
        self.scan_area = scan_area or {"mode": "fullscreen"}
        self.scan_speed_ms = max(50, scan_speed_ms)
        self.cooldown_seconds = cooldown_seconds
        self.ocr = ocr_wrapper or OCRWrapper()
        self.ignore_case = ignore_case
        self.ignore_space = ignore_space
        self.skip_frames = max(1, skip_frames)  # Process every Nth frame
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_sent: Dict[str, float] = {}
        self._frame_count = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._frame_count = 0
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        # Lower thread priority to reduce system impact
        import os
        import threading as thread_module
        self._thread.start()
        logger.info("Scanner started")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)
        logger.info("Scanner stopped")

    def _capture(self) -> Tuple[np.ndarray, dict]:
        with mss.mss() as sct:
            if self.scan_area.get("mode") == "region":
                region = {
                    "left": int(self.scan_area.get("x", 0)),
                    "top": int(self.scan_area.get("y", 0)),
                    "width": max(1, int(self.scan_area.get("width", 0))),
                    "height": max(1, int(self.scan_area.get("height", 0))),
                }
            else:
                monitor = sct.monitors[0]
                if isinstance(monitor, dict):
                    region = {
                        "left": int(monitor.get("left", 0)),
                        "top": int(monitor.get("top", 0)),
                        "width": max(1, int(monitor.get("width", 0))),
                        "height": max(1, int(monitor.get("height", 0))),
                    }
                else:
                    left, top, width, height = monitor[:4]
                    region = {"left": int(left), "top": int(top), "width": max(1, int(width)), "height": max(1, int(height))}
            img = np.array(sct.grab(region))
            return img[..., :3], region

    def _preprocess(self, img: np.ndarray) -> np.ndarray:
        """Enhance image quality before OCR."""
        if len(img.shape) == 3 and img.shape[2] >= 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        elif len(img.shape) == 3 and img.shape[2] == 4:
            gray = cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
        else:
            gray = img

        h, w = gray.shape[:2]
        # Upscale small regions to improve recognition
        if max(h, w) < 600:
            scale = 600.0 / max(h, w)
            gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_LINEAR)
            h, w = gray.shape[:2]

        # Normalize contrast and reduce noise
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        blurred = cv2.GaussianBlur(enhanced, (3, 3), 0)

        # Apply threshold only if the image is already moderately well-textured
        _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return thresh


    _OCR_CONFUSION_MAP = str.maketrans({
        "0": "o",
        "1": "i",
        "2": "z",
        "3": "e",
        "4": "a",
        "5": "s",
        "6": "g",
        "7": "t",
        "8": "b",
        "9": "g",
        "$": "s",
        "@": "a",
        "|": "i",
        "!": "i",
        "l": "i",
        "I": "i",
    })

    def _build_matchers(self) -> List[Tuple[str, Pattern[str]]]:
        matchers: List[Tuple[str, Pattern[str]]] = []
        for keyword in self.keywords:
            normalized = keyword.strip()
            if not normalized:
                continue
            if normalized.startswith("/") and normalized.endswith("/"):
                try:
                    pattern = re.compile(normalized[1:-1], re.IGNORECASE if self.ignore_case else 0)
                    matchers.append((keyword, pattern))
                    continue
                except re.error:
                    pass
            normalized = self._normalize_text(normalized)
            escaped = re.escape(normalized)
            pattern = re.compile(escaped)
            matchers.append((keyword, pattern))
        return matchers

    def _normalize_text(self, text: str) -> str:
        if self.ignore_case:
            text = text.lower()
        if self.ignore_space:
            text = re.sub(r"[^0-9a-zA-Z]", "", text)
        else:
            text = re.sub(r"[^0-9a-zA-Z ]", "", text)
            text = " ".join(text.split())
        return text.translate(self._OCR_CONFUSION_MAP)

    def _partial_ratio(self, s1: str, s2: str) -> float:
        if not s1 or not s2:
            return 0.0
        if len(s1) <= len(s2):
            short, long = s1, s2
        else:
            short, long = s2, s1

        max_ratio = 0.0
        if not short or not long:
            return 0.0

        window_size = len(short)
        for start in range(0, max(1, len(long) - window_size + 1)):
            substring = long[start : start + window_size]
            ratio = difflib.SequenceMatcher(None, short, substring).ratio()
            if ratio > max_ratio:
                max_ratio = ratio
            if max_ratio >= 0.95:
                return max_ratio
        return max_ratio

    def _similar_enough(self, keyword: str, text_segment: str) -> bool:
        if not keyword or not text_segment:
            return False

        ratio = difflib.SequenceMatcher(None, keyword, text_segment).ratio()
        partial = self._partial_ratio(keyword, text_segment)
        return max(ratio, partial) >= 0.58

    def _candidate_segments(self, words: List[str], max_span: int = 4) -> List[str]:
        candidates: List[str] = []
        for start in range(len(words)):
            segment = ""
            for span in range(1, min(max_span, len(words) - start) + 1):
                if span == 1:
                    segment = words[start]
                else:
                    segment += " " + words[start + span - 1]
                candidates.append(self._normalize_text(segment))
        return candidates

    def _matches(self, text: str, words: List[str]) -> List[str]:
        normalized_text = self._normalize_text(text)
        matchers = self._build_matchers()
        found: List[str] = []
        candidates = self._candidate_segments(words)
        for keyword, pattern in matchers:
            if pattern.search(normalized_text):
                found.append(keyword)
                continue
            normalized_keyword = self._normalize_text(keyword)
            for segment in candidates:
                if self._similar_enough(normalized_keyword, segment):
                    found.append(keyword)
                    break
        return found

    def _save_screenshot(self, img: np.ndarray) -> str:
        path = Path(__file__).parent.parent.joinpath("logs")
        path.mkdir(parents=True, exist_ok=True)
        filename = path.joinpath(f"screenshot_{int(time.time())}.png")
        try:
            # save RGB
            cv2.imwrite(str(filename), cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
        except Exception:
            # fallback using Pillow
            from PIL import Image

            Image.fromarray(img).save(filename)
        return str(filename)

    def _run_loop(self) -> None:
        region_logged = False
        while not self._stop_event.is_set():
            start = time.time()
            try:
                self._frame_count += 1
                # Skip frames for efficiency
                should_ocr = (self._frame_count % self.skip_frames) == 0
                
                img, region = self._capture()
                if not region_logged:
                    logger.info(f"Capture region: {region}")
                    logger.info(f"Image shape: {img.shape}")
                    # Save first frame for debugging
                    debug_path = Path(__file__).parent.parent.joinpath("logs/debug_capture_0.png")
                    cv2.imwrite(str(debug_path), cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
                    logger.info(f"Debug capture saved to: {debug_path}")
                    region_logged = True
                
                # Only OCR every Nth frame
                if should_ocr:
                    proc = self._preprocess(img)
                    words = self.ocr.read_words(proc)
                    text = " ".join(words)
                    matches = self._matches(text, words)

                    # Only log on matches to reduce log spam
                    if words:
                        logger.info("OCR words: %s", words[:20])
                    if text:
                        logger.info("OCR text: %s", text[:200])
                    if matches:
                        logger.info("Keyword matches found: %s", matches)
                        for k in matches:
                            last = self._last_sent.get(k, 0)
                            if time.time() - last >= self.cooldown_seconds:
                                screenshot_path = self._save_screenshot(img)
                                computer = get_computer_name()
                                ok = self.discord.send_image(k, computer, screenshot_path)
                                logger.info(f"Keyword {k} detected; discord send={ok}")
                                self._last_sent[k] = time.time()
            except Exception as exc:
                logger.exception("Error in scanner loop: %s", exc)
            
            elapsed = (time.time() - start) * 1000.0
            wait = max(0, self.scan_speed_ms - elapsed) / 1000.0
            # use event wait to be interruptible
            self._stop_event.wait(wait)
