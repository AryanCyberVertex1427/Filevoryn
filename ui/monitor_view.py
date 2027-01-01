"""Dashboard controls for one non-persistent folder watch."""
import tkinter as tk
import sqlite3
from core import activity
from ui.activity_view import show_history
from collections import deque
from datetime import datetime
from pathlib import Path
from tkinter import filedialog
from core.monitor import snapshot, changes
from ui.batch_view import _panel, _action, PANEL, WHITE, ACCENT


class Monitor:
    def __init__(self, app):
        self.app = app
        self.root = None
        self.previous = None
        self.job = None
        self.save_counts = False
        self.history_error = False
        self.history = deque(maxlen=200)
        self.status = "Choose a folder to start."
        self.panel = None
        self.unread = 0

    def show(self):
        if self.app.grab_current() or self.panel is not None:
            return
        self.unread = 0
        self.app.title("Filevoryn | File Integrity Verification")
        panel = self.panel = _panel(self.app)
        panel.place(relx=.5, rely=.5, anchor="center", relwidth=.88)
        panel.lift()
        panel.grab_set()
        self.heading = tk.Label(panel, bg=PANEL, fg=ACCENT, anchor="w", justify="left",
                                font=("Segoe UI", 17, "bold"))
        self.heading.pack(fill="x", padx=22, pady=(18, 6))
        self.note = tk.Label(panel, bg=PANEL, fg="#BCD0DB", anchor="w", justify="left",
                             font=("Segoe UI", 12),
                             text="Metadata checks every 3 seconds can miss brief changes. "
                                  "Use Verify folder for SHA-256. Last 200 events kept in memory.")
        self.note.pack(fill="x", padx=22, pady=(0, 12))
        bar = tk.Frame(panel, bg=PANEL)
        bar.pack(side="bottom", fill="x", padx=14, pady=10)
        self.toggle = _action(bar, "Choose folder", self.switch, True)
        self.toggle.pack(side="left")
        _action(bar, "Clear events", self.clear).pack(side="left", padx=8)
        self.saved = _action(bar, "History", lambda: show_history(self))
        self.saved.pack(side="left")
        close = _action(bar, "Back to dashboard", self.hide)
        close.pack(side="right")
        for button in bar.winfo_children():
            button.configure(font=("Segoe UI", 12, "bold"))
        self.log = tk.Text(panel, bg="#101C25", fg=WHITE, bd=0, highlightthickness=0,
                           wrap="char", padx=15, pady=8, spacing1=9, spacing3=9,
                           height=3, width=1, font=("Segoe UI", 15))
        self.log.tag_configure("time", foreground="#A8C2D4", font=("Segoe UI", 13))
        for kind, color in (("Changed", "#FFBD6B"), ("Added", "#57E6AF"),
                            ("No longer seen", "#FF8796"), ("info", ACCENT)):
            self.log.tag_configure(kind, foreground=color, font=("Segoe UI", 15, "bold"))
        self._shown = None
        panel.bind("<Configure>", self._fit)
        self.log.pack(fill="both", expand=True, padx=14, pady=(8, 0))
        for item in [self.log, *bar.winfo_children()]:
            item.bind("<Escape>", self.hide)
        close.focus_set()
        self.render()

    def _fit(self, event=None):
        if self.panel is None:
            return
        unit = self.panel.winfo_fpixels("1i") / 96
        width = int(self.app.winfo_width() * .88)
        rows = min(8, max(3, len(self.history)))
        height = min(int((245 + 46 * rows) * unit), int(self.app.winfo_height() * .86))
        self.heading.configure(wraplength=max(100, width - 50))
        self.note.configure(wraplength=max(100, width - 50))
        self.panel.place_configure(height=height)

    def hide(self, event=None):
        self.panel.destroy()
        self.panel = None

    def render(self):
        label = "Monitoring" if self.root else "Monitor folder"
        if self.unread:
            label += f"  •  {self.unread}"
        self.app.monitor_button.configure(text=label, text_color="#FFBF69" if self.unread else ACCENT)
        if self.panel is None:
            return
        self.saved.configure(text="Saving" if self.save_counts else "History")
        self.heading.configure(text="History write failed • saving off" if self.history_error else self.status)
        self.toggle.configure(text="Stop" if self.root else "Choose folder")
        current = tuple(self.history)
        if current == self._shown:
            return
        self._shown = current
        self._fit()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        if not current:
            self.log.insert("end", "No events yet.", "time")
        for index, entry in enumerate(current):
            stamp, _, description = entry.partition("    ")
            kind, _, name = description.partition("    ")
            if index:
                self.log.insert("end", chr(10))
            self.log.insert("end", stamp + "     ", "time")
            if not name:
                kind, _, name = description.partition(" • ")
            tag = kind if kind in ("Changed", "Added", "No longer seen") else "info"
            self.log.insert("end", kind, tag)
            if name:
                self.log.insert("end", "     " + name)
        self.log.yview_moveto(0)
        self.log.configure(state="disabled")

    def clear(self):
        self.history.clear()
        self.render()

    def event(self, text):
        self.history.appendleft(datetime.now().strftime("%H:%M:%S") + "    " + text)
        if self.panel is None:
            self.unread += 1

    def switch(self):
        if self.root:
            if self.job is not None:
                self.app.after_cancel(self.job)
                self.job = None
            self.save_counts = self.history_error = False
            self.root = self.previous = None
            self.status = "Monitoring stopped."
            self.event(self.status)
        else:
            folder = filedialog.askdirectory(parent=self.app, mustexist=True,
                                             title="Choose a folder to monitor")
            if not folder:
                return
            self.root = Path(folder)
            self.history.clear()
            self.status = "Reading initial file list…"
            self.poll()
        self.render()

    def poll(self, future=None):
        if future is None:
            future = self.app.executor.submit(snapshot, self.root)
        if not future.done():
            self.job = self.app.after(150, self.poll, future)
            return
        try:
            files, skipped = future.result()
        except Exception as exc:
            self.status = (str(exc) if isinstance(exc, ValueError) else
                           "Folder unavailable or scan interrupted. Check access and restart.")
            self.event("Stopped • " + self.status)
            self.save_counts = self.history_error = False
            self.root = self.previous = self.job = None
        else:
            if self.previous is None:
                self.event("Started • " + self.root.name)
            else:
                events = list(changes(self.previous, files))
                if events and self.save_counts:
                    try:
                        activity.record(kind for kind, _ in events)
                    except (ValueError, OSError, sqlite3.Error):
                        self.save_counts = False
                        self.history_error = True
                        self.event("History write failed")
                if events and self.panel is None:
                    self.app.title(f"Filevoryn | {len(events)} file events detected")
                for kind, name in events:
                    self.event(f"{kind}    {name}")
            self.previous = files
            unit = "file" if len(files) == 1 else "files"
            self.status = f"{self.root.name}   •   {len(files)} {unit}   •   {skipped} skipped   •   {datetime.now():%H:%M:%S}"
            self.job = self.app.after(3000, self.poll)
        self.render()
