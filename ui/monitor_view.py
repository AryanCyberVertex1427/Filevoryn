"""Dashboard controls for one non-persistent folder watch."""
import tkinter as tk
from tkinter import font as tkfont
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
        panel.place(relx=.5, rely=.5, anchor="center")
        panel.lift()
        panel.grab_set()
        self.heading = tk.Label(panel, bg=PANEL, fg=ACCENT, anchor="w", justify="left",
                                font=("Segoe UI", 17, "bold"))
        self.heading.pack(fill="x", padx=26, pady=(22, 4))
        self.details = tk.Label(panel, bg=PANEL, fg=WHITE, anchor="w", justify="left",
                                font=("Segoe UI", 12, "bold"))
        self.details.pack(fill="x", padx=26, pady=(0, 12))
        self.note = tk.Label(panel, bg=PANEL, fg="#ABC3D0", anchor="w", justify="left",
                             font=("Segoe UI", 11),
                             text="Metadata checks every 3 seconds can miss brief changes.\n"
                                  "Use Verify folder for SHA-256. The last 200 events stay in memory.")
        self.note.pack(fill="x", padx=26, pady=(0, 18))
        self.bar = bar = tk.Frame(panel, bg=PANEL)
        bar.pack(side="bottom", fill="x", padx=24, pady=18)
        self.toggle = _action(bar, "Choose folder", self.switch, True)
        self.toggle.pack(side="left")
        _action(bar, "Clear events", self.clear).pack(side="left", padx=8)
        self.saved = _action(bar, "History", lambda: show_history(self))
        self.saved.pack(side="left")
        close = _action(bar, "Back to dashboard", self.hide)
        close.pack(side="right")
        for button in bar.winfo_children():
            button.configure(font=("Segoe UI", 12, "bold"))
        body = tk.Frame(panel, bg="#101C25")
        body.pack(fill="both", expand=True, padx=24)
        self.log = tk.Text(body, bg="#101C25", fg=WHITE, bd=0, highlightthickness=0,
                           wrap="word", padx=18, pady=12, spacing1=8, spacing3=8,
                           height=3, width=1, font=("Segoe UI", 13))
        self.log.tag_configure("time", foreground="#A8C2D4", font=("Segoe UI", 13))
        for kind, color in (("Changed", "#FFBD6B"), ("Added", "#57E6AF"),
                            ("No longer seen", "#FF8796"), ("info", ACCENT)):
            self.log.tag_configure(kind, foreground=color, font=("Segoe UI", 13, "bold"))
        self._shown = None
        scroll = tk.Scrollbar(body, command=self.log.yview)

        def scroll_range(first, last):
            scroll.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                scroll.pack_forget()
            elif not scroll.winfo_manager():
                scroll.pack(side="right", fill="y", before=self.log)

        self.log.configure(yscrollcommand=scroll_range)
        self.log.pack(side="left", fill="both", expand=True)
        self._time_font = tkfont.Font(root=panel, family="Segoe UI", size=13)
        self._event_font = tkfont.Font(root=panel, family="Segoe UI", size=13, weight="bold")
        self._resize_id = tk.Misc.bind(self.app, "<Configure>", self._fit, add="+")
        for item in [self.log, *bar.winfo_children()]:
            item.bind("<Escape>", self.hide)
        close.focus_set()
        self.render()

    def _fit(self, event=None):
        if self.panel is None:
            return
        if event is not None and event.widget is not self.app:
            return
        font = self._event_font
        first = self._time_font.measure("00:00:00    ")
        second = first + font.measure("No longer seen    ")
        names = [entry.split("    ", 2)[-1] for entry in self.history]
        longest = max((self._time_font.measure(name) for name in names), default=0)
        preferred = max(self.bar.winfo_reqwidth() + 86, font.measure("0") * 76,
                        second + longest + 116)
        width = min(preferred, font.measure("0") * 94, int(self.app.winfo_width() * .94))
        for label in (self.heading, self.details, self.note):
            label.configure(wraplength=max(100, width - 60))
        self.log.configure(tabs=(first, second))
        rows = min(8, max(2, len(self.history)))
        chrome = (self.heading.winfo_reqheight() + self.note.winfo_reqheight()
                  + self.details.winfo_reqheight() + self.bar.winfo_reqheight() + 124)
        height = chrome + rows * (font.metrics("linespace") + 16)
        self.panel.place_configure(width=width, height=min(height, int(self.app.winfo_height() * .88)))

    def hide(self, event=None):
        tk.Misc.unbind(self.app, "<Configure>", self._resize_id)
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
        self.heading.configure(text=self.root.name if self.root else "Folder monitoring")
        self.details.configure(text="History write failed • saving off" if self.history_error else self.status,
                               fg="#FF8796" if self.history_error else WHITE)
        self.toggle.configure(text="Stop" if self.root else "Choose folder")
        current = tuple(self.history)
        self._fit()
        if current == self._shown:
            return
        self._shown = current
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        if not current:
            self.log.insert("end", "No events yet.", "time")
        for index, entry in enumerate(current):
            stamp, _, description = entry.partition("    ")
            kind, _, name = description.partition("    ")
            if index:
                self.log.insert("end", chr(10))
            self.log.insert("end", stamp + "\t", "time")
            if not name:
                kind, _, name = description.partition(" • ")
            tag = kind if kind in ("Changed", "Added", "No longer seen") else "info"
            self.log.insert("end", kind, (tag,))
            if name:
                self.log.insert("end", "\t" + name)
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
            self.status = f"{len(files)} {unit}   •   {skipped} skipped   •   Last check {datetime.now():%H:%M:%S}"
            self.job = self.app.after(3000, self.poll)
        self.render()
