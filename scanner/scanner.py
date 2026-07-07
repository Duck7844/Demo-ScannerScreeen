"""Screen scanner that captures, runs OCR and triggers Discord sender."""
from __future__ import annotations

import io
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import mss
import numpy as np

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
        """Minimal preprocessing for EasyOCR - convert to grayscale and resize."""
        if len(img.shape) == 3 and img.shape[2] >= 3:
            # BGR to grayscale
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        elif len(img.shape) == 3 and img.shape[2] == 4:
            # BGRA to grayscale
            gray = cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
        else:
            gray = img
        
        # Resize to max 800px for speed (OCR doesn't need full resolution)
        h, w = gray.shape[:2]
        if max(h, w) > 800:
            scale = 800.0 / max(h, w)
            gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        
        return gray


    def _matches(self, text: str) -> List[str]:
        if self.ignore_space:
            text = text.replace(" ", "")
        if self.ignore_case:
            text = text.lower()
            keywords = [k.lower().replace(" ", "") if self.ignore_space else k.lower() for k in self.keywords]
        else:
            keywords = [k.replace(" ", "") if self.ignore_space else k for k in self.keywords]
        found: List[str] = []
        for k in keywords:
            if k and k in text:
                found.append(k)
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
                    text = self.ocr.read_text(proc)
                    matches = self._matches(text)
                    
                    # Only log on matches to reduce log spam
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
