"""Local history controls. Recording ends when a folder watch ends."""
import sqlite3
import tkinter as tk
from ui.report_view import save_report
from core import activity
from ui.batch_view import _action, _panel, ACCENT, PANEL, WHITE


def show_history(monitor):
    panel = _panel(monitor.app)
    monitor.panel.lower(monitor.app.dashboard)
    panel.place(relx=.5, rely=.5, relwidth=.88, anchor="center")
    panel.lift()
    panel.grab_set()
    title = tk.Label(panel, bg=PANEL, fg=ACCENT, font=("Segoe UI", 18, "bold"))
    title.pack(anchor="w", padx=22, pady=(16, 6))
    note = tk.Label(panel, bg=PANEL, fg="#BCD0DB", font=("Segoe UI", 12),
                    anchor="w", justify="left", wraplength=620,
                    text="Up to 200 summaries across folders. Times and counts are saved "
                         "unencrypted on this PC. Saving ends when monitoring stops. Saved entries remain.")
    note.pack(fill="x", padx=22)
    bar = tk.Frame(panel, bg=PANEL)
    bar.pack(side="bottom", fill="x", padx=14, pady=10)
    log = tk.Text(panel, bg="#101C25", fg=WHITE, wrap="word", font=("Segoe UI", 15),
                  relief="flat", spacing1=9, spacing3=9, padx=14, pady=8, width=1, height=2)
    for tag, color in (("added", "#57E6AF"), ("changed", "#FFBD6B"), ("missing", "#FF8796")):
        log.tag_configure(tag, foreground=color, font=("Segoe UI", 15, "bold"))
    log.tag_configure("time", foreground="#BCD0DB", font=("Segoe UI", 13))
    log.tag_configure("zero", foreground="#A8C2D4")
    log.pack(fill="both", expand=True, padx=16, pady=10)

    row_count = 0

    def fit(event=None):
        width = int(monitor.app.winfo_width() * .88)
        note.configure(wraplength=max(200, width - 50))
        unit = panel.winfo_fpixels("1i") / 96
        rows = min(8, max(2, row_count))
        height = min(int((224 + rows * 48) * unit), int(monitor.app.winfo_height() * .86))
        panel.place_configure(height=height)

    panel.bind("<Configure>", fit)

    def refresh():
        nonlocal row_count
        export.configure(state="disabled", command=lambda: None)
        row_count = 0
        state = "Recording" if monitor.root else "Next session"
        title.configure(text="Saved activity   •   " + (state if monitor.save_counts else "Off"))
        label = "Save this session" if monitor.root else "Save next session"
        toggle.configure(text="Stop saving" if monitor.save_counts else label)
        log.configure(state="normal")
        log.delete("1.0", "end")
        try:
            rows = activity.summaries()
            row_count = len(rows)
            if rows:
                export.configure(state="normal", command=lambda: save_report(
                    monitor.app, export, "activity", rows))
            if not rows:
                log.insert("end", "No saved changes.")
            for index, (stamp, added, changed, missing) in enumerate(rows):
                if index:
                    log.insert("end", chr(10))
                log.insert("end", str(stamp), "time")
                for label, value, tag in (("Added", added, "added"), ("Changed", changed, "changed"),
                                          ("No longer seen", missing, "missing")):
                    log.insert("end", f"     {label} {value}", tag if value else "zero")
        except (ValueError, OSError, sqlite3.Error):
            title.configure(text="History unavailable")
        log.configure(state="disabled")
        fit()

    def switch():
        monitor.save_counts = not monitor.save_counts
        monitor.history_error = False
        monitor.render()
        refresh()

    def clear():
        if erase.cget("text") == "Delete history":
            erase.configure(text="Confirm delete")
            return
        try:
            activity.erase()
            erase.configure(text="Delete history")
            refresh()
        except (ValueError, OSError, sqlite3.Error):
            title.configure(text="Could not delete history")

    def back(event=None):
        panel.destroy()
        monitor.panel.lift()
        monitor.panel.grab_set()
        monitor.log.focus_set()

    toggle = _action(bar, "Save this session", switch, True)
    toggle.pack(side="left")
    erase = _action(bar, "Delete history", clear)
    erase.pack(side="left", padx=6)
    export = _action(bar, "Export CSV", lambda: None)
    export.pack(side="left")
    close = _action(bar, "Back", back)
    close.pack(side="right")
    for button in (toggle, erase, export, close):
        button.configure(font=("Segoe UI", 12, "bold"))
    for item in (toggle, erase, export, close, log):
        item.bind("<Escape>", back)
    close.focus_set()
    refresh()
