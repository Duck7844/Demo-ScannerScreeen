"""Simple area selector using a transparent fullscreen Tk window."""
from __future__ import annotations

import tkinter as tk
from typing import Tuple


def select_area() -> Tuple[int, int, int, int] | None:
    """Open a fullscreen overlay to let the user drag-select a rectangle.

    Returns (x, y, w, h) in screen coordinates or None if cancelled.
    """
    try:
        root = tk.Tk()
        root.attributes("-fullscreen", True)
        root.attributes("-alpha", 0.3)
        root.attributes("-topmost", True)
        root.configure(bg="black")
    except Exception:
        return None

    start_x = start_y = 0
    rect_id = None

    result = {}

    canvas = tk.Canvas(root, cursor="cross", bg="black")
    canvas.pack(fill=tk.BOTH, expand=True)

    def on_down(event: tk.Event) -> None:
        nonlocal start_x, start_y, rect_id
        start_x, start_y = event.x_root, event.y_root
        rect_id = canvas.create_rectangle(event.x, event.y, event.x + 1, event.y + 1, outline="red", width=2)

    def on_move(event: tk.Event) -> None:
        nonlocal rect_id
        if rect_id:
            canvas.coords(rect_id, start_x - root.winfo_rootx(), start_y - root.winfo_rooty(), event.x_root - root.winfo_rootx(), event.y_root - root.winfo_rooty())

    def on_up(event: tk.Event) -> None:
        x1, y1 = start_x, start_y
        x2, y2 = event.x_root, event.y_root
        x, y = min(x1, x2), min(y1, y2)
        w, h = abs(x2 - x1), abs(y2 - y1)
        result["area"] = (x, y, w, h)
        root.destroy()

    def on_key(event: tk.Event) -> None:
        # Esc to cancel
        if event.keysym == "Escape":
            result.clear()
            root.destroy()

    canvas.bind("<ButtonPress-1>", on_down)
    canvas.bind("<B1-Motion>", on_move)
    canvas.bind("<ButtonRelease-1>", on_up)
    root.bind("<Key>", on_key)
    try:
        root.mainloop()
    except Exception:
        return None
    return result.get("area")
