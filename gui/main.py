"""Main GUI application using CustomTkinter."""
from __future__ import annotations

import os
import threading
import tkinter as tk
from typing import List

import customtkinter as ctk
import tkinter.messagebox as mb

from config.manager import cfg
from discord.webhook import DiscordSender
from ocr.ocr import OCRWrapper
from scanner.scanner import Scanner
from utils.logger import get_logger
from utils.system import get_cpu_ram
from gui.area_selector import select_area


logger = get_logger(__name__)


class MainApp:
    def __init__(self) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.root = ctk.CTk()
        self.root.title("Scanner")
        self.root.geometry("900x600")
        self._build_ui()
        self.scanner: Scanner | None = None
        self._update_stats()

    def _build_ui(self) -> None:
        frame = ctk.CTkFrame(self.root)
        frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        # Discord
        discord_lbl = ctk.CTkLabel(frame, text="Discord Webhook URL")
        discord_lbl.grid(row=0, column=0, sticky="w")
        self.webhook_entry = ctk.CTkEntry(frame, width=600)
        self.webhook_entry.grid(row=1, column=0, columnspan=3, sticky="w")
        self.webhook_entry.insert(0, cfg.get("webhook_url", ""))
        test_btn = ctk.CTkButton(frame, text="Test Webhook", command=self._test_webhook)
        test_btn.grid(row=1, column=3, padx=8)

        # Keywords
        kw_lbl = ctk.CTkLabel(frame, text="Keywords")
        kw_lbl.grid(row=2, column=0, sticky="w", pady=(12, 0))
        self.kw_listbox = tk.Listbox(frame, height=6)
        self.kw_listbox.grid(row=3, column=0, sticky="nsew")
        kw_frame = ctk.CTkFrame(frame)
        kw_frame.grid(row=3, column=1, padx=8, sticky="n")
        add_btn = ctk.CTkButton(kw_frame, text="Add", command=self._add_keyword)
        add_btn.pack(pady=4)
        edit_btn = ctk.CTkButton(kw_frame, text="Edit", command=self._edit_keyword)
        edit_btn.pack(pady=4)
        remove_btn = ctk.CTkButton(kw_frame, text="Remove", command=self._remove_keyword)
        remove_btn.pack(pady=4)

        # Load keywords from config, with defaults
        keywords = cfg.get("keywords", ["Legendary", "Secret", "Mythic"])
        if not keywords:
            keywords = ["Legendary", "Secret", "Mythic"]
        for kw in keywords:
            self.kw_listbox.insert(tk.END, kw)

        # Scan area
        area_lbl = ctk.CTkLabel(frame, text="Scan Area")
        area_lbl.grid(row=2, column=2, sticky="w", pady=(12, 0))
        self.area_mode = ctk.CTkSegmentedButton(frame, values=["fullscreen", "region"], command=self._on_area_mode)
        self.area_mode.grid(row=3, column=2, sticky="w")
        scan_mode = cfg.get("scan_area", {}).get("mode", "fullscreen")
        self.area_mode.set(scan_mode)
        self.area_info_lbl = ctk.CTkLabel(frame, text="Area: Fullscreen", text_color="gray")
        self.area_info_lbl.grid(row=3, column=3, sticky="w", padx=8)
        self.select_area_btn = ctk.CTkButton(frame, text="Select Area", command=self._select_area)
        self.select_area_btn.grid(row=4, column=2, sticky="w", pady=8)
        self._update_area_label()

        # Scan speed and cooldown
        speed_lbl = ctk.CTkLabel(frame, text="Scan Speed (ms)")
        speed_lbl.grid(row=5, column=0, sticky="w", pady=(12, 0))
        self.speed_var = ctk.CTkComboBox(frame, values=["100", "250", "500", "1000", "2000"])
        self.speed_var.grid(row=6, column=0, sticky="w")
        self.speed_var.set(str(cfg.get("scan_speed_ms", 500)))

        cooldown_lbl = ctk.CTkLabel(frame, text="Cooldown (s)")
        cooldown_lbl.grid(row=5, column=1, sticky="w", pady=(12, 0))
        self.cool_var = ctk.CTkComboBox(frame, values=["5", "10", "30", "60"])
        self.cool_var.grid(row=6, column=1, sticky="w")
        self.cool_var.set(str(cfg.get("cooldown_seconds", 10)))

        # Performance optimization
        perf_lbl = ctk.CTkLabel(frame, text="OCR Frequency")
        perf_lbl.grid(row=5, column=2, sticky="w", pady=(12, 0))
        self.skip_frames_var = ctk.CTkComboBox(frame, values=["1 (Every frame)", "3 (Every 3rd)", "5 (Every 5th)", "10 (Every 10th)"])
        self.skip_frames_var.grid(row=6, column=2, sticky="w")
        skip_val = cfg.get("skip_frames", 3)
        self.skip_frames_var.set(f"{skip_val} (Every {skip_val}{'th' if skip_val >= 3 else ('st' if skip_val == 1 else 'nd')})".replace("(Every 1", "(Every"))

        # Controls
        self.start_btn = ctk.CTkButton(frame, text="Start Scan", command=self._start_scan)
        self.start_btn.grid(row=7, column=0, pady=16)
        self.stop_btn = ctk.CTkButton(frame, text="Stop Scan", command=self._stop_scan, state=tk.DISABLED)
        self.stop_btn.grid(row=7, column=1, pady=16)

        # Status
        self.status_lbl = ctk.CTkLabel(frame, text="Status: Stopped")
        self.status_lbl.grid(row=8, column=0, sticky="w")
        self.stats_lbl = ctk.CTkLabel(frame, text="FPS: 0 | CPU: 0% | RAM: 0%")
        self.stats_lbl.grid(row=8, column=1, sticky="w")

    def _add_keyword(self) -> None:
        def do_add() -> None:
            val = entry.get().strip()
            if val:
                self.kw_listbox.insert(tk.END, val)
                win.destroy()

        win = ctk.CTkToplevel(self.root)
        win.title("Add Keyword")
        entry = ctk.CTkEntry(win)
        entry.pack(padx=8, pady=8)
        btn = ctk.CTkButton(win, text="Add", command=do_add)
        btn.pack(pady=4)

    def _edit_keyword(self) -> None:
        sel = self.kw_listbox.curselection()
        if not sel:
            return
        idx = sel[0]

        def do_edit() -> None:
            val = entry.get().strip()
            if val:
                self.kw_listbox.delete(idx)
                self.kw_listbox.insert(idx, val)
                win.destroy()

        win = ctk.CTkToplevel(self.root)
        win.title("Edit Keyword")
        entry = ctk.CTkEntry(win)
        entry.insert(0, self.kw_listbox.get(idx))
        entry.pack(padx=8, pady=8)
        btn = ctk.CTkButton(win, text="Save", command=do_edit)
        btn.pack(pady=4)

    def _remove_keyword(self) -> None:
        sel = self.kw_listbox.curselection()
        if not sel:
            return
        self.kw_listbox.delete(sel[0])

    def _on_area_mode(self, val: str) -> None:
        # Update scan area config based on selection
        if val == "fullscreen":
            cfg.set("scan_area", {"mode": "fullscreen"})
        cfg.save()
        self._update_area_label()

    def _update_area_label(self) -> None:
        area = cfg.get("scan_area", {"mode": "fullscreen"})
        if area.get("mode") == "region":
            x = area.get("x", 0)
            y = area.get("y", 0)
            w = area.get("width", 0)
            h = area.get("height", 0)
            self.area_info_lbl.configure(text=f"Area: ({x}, {y}, {w}x{h})")
        else:
            self.area_info_lbl.configure(text="Area: Fullscreen")

    def _select_area(self) -> None:
        area = select_area()
        if area:
            x, y, w, h = area
            cfg.set("scan_area", {"mode": "region", "x": x, "y": y, "width": w, "height": h})
            cfg.save()
            self._update_area_label()
            logger.info(f"Selected scan area: x={x}, y={y}, w={w}, h={h}")

    def _test_webhook(self) -> None:
        url = self.webhook_entry.get().strip()
        if not url:
            mb.showerror("Error", "Webhook URL is empty")
            return
        sender = DiscordSender(url)
        ok = sender.test_webhook()
        mb.showinfo("Webhook Test", "Success" if ok else "Failed")

    def _start_scan(self) -> None:
        webhook = self.webhook_entry.get().strip()
        if not webhook:
            logger.warning("No webhook configured")
            mb.showerror("Error", "Please enter Discord Webhook URL")
            return
        # Save config
        cfg.set("webhook_url", webhook)
        keywords = [self.kw_listbox.get(i) for i in range(self.kw_listbox.size())]
        cfg.set("keywords", keywords)
        cfg.set("scan_speed_ms", int(self.speed_var.get()))
        cfg.set("cooldown_seconds", int(self.cool_var.get()))
        # Extract skip_frames from the display string
        skip_str = self.skip_frames_var.get().split()[0]
        cfg.set("skip_frames", int(skip_str))
        cfg.save()
        
        sender = DiscordSender(webhook)
        ocr = OCRWrapper()
        area = cfg.get("scan_area", {"mode": "fullscreen"})
        speed = int(self.speed_var.get())
        cooldown = int(self.cool_var.get())
        skip = int(skip_str)
        self.scanner = Scanner(keywords, sender, scan_area=area, scan_speed_ms=speed, cooldown_seconds=cooldown, ocr_wrapper=ocr, skip_frames=skip)
        self.scanner.start()
        self.start_btn.configure(state=tk.DISABLED)
        self.stop_btn.configure(state=tk.NORMAL)
        self.status_lbl.configure(text="Status: Running")

    def _stop_scan(self) -> None:
        if self.scanner:
            self.scanner.stop()
            self.scanner = None
        self.start_btn.configure(state=tk.NORMAL)
        self.stop_btn.configure(state=tk.DISABLED)
        self.status_lbl.configure(text="Status: Stopped")

    def _update_stats(self) -> None:
        cpu, ram = get_cpu_ram()
        self.stats_lbl.configure(text=f"CPU: {cpu:.0f}% | RAM: {ram:.0f}%")
        self.root.after(1000, self._update_stats)

    def run(self) -> None:
        self.root.mainloop()
