"""Explicit destination selection for aggregate CSV reports."""
from tkinter import filedialog
from core.reports import export


def save_report(app, button, kind, data):
    try:
        folder = filedialog.askdirectory(
            parent=app, mustexist=True,
            title="Save unencrypted totals CSV • Choose a private folder outside Filevoryn and Git repositories"
        )
        if not folder:
            return
        export(folder, kind, data)
    except (OSError, ValueError, TypeError):
        button.configure(text="Export failed")
        return
    button.configure(text="CSV saved")
    button.after(3500, lambda: button.configure(text="Export CSV"))
