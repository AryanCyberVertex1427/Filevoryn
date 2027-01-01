"""Local batch selection and result window."""
from collections import Counter
from pathlib import Path
import tkinter as tk
from ui.report_view import save_report
from tkinter import filedialog

from core.batch import scan, LIMIT


PANEL = "#0B141B"
ACCENT = "#00DEFF"
HOVER = "#10343B"
WHITE = "#F2FAFF"


def _panel(app):
    return tk.Frame(app, bg=PANEL, highlightbackground=ACCENT,
                    highlightcolor=ACCENT, highlightthickness=1, bd=0)


def _action(parent, text, command, primary=False):
    bg, fg = (ACCENT, "#03141B") if primary else (PANEL, WHITE)
    hover = "#65EFFF" if primary else HOVER
    item = tk.Button(parent, text=text, command=command, anchor="center" if primary else "w",
                     bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
                     font=("Segoe UI", 11, "bold" if primary else "normal"),
                     relief="flat", bd=0, padx=15, pady=6, cursor="hand2",
                     highlightbackground=PANEL, highlightcolor=ACCENT,
                     highlightthickness=1, takefocus=True)
    item.bind("<Enter>", lambda e: e.widget.configure(bg=hover))
    item.bind("<Leave>", lambda e: e.widget.configure(bg=bg))
    item.bind("<Return>", lambda e: item.invoke())
    return item


def show_menu(app):
    if app.is_processing or app.grab_current() is not None:
        return
    menu = _panel(app)
    button = app.select_button
    items = []

    def close(event=None, action=None):
        if menu.winfo_exists():
            menu.grab_release()
            menu.destroy()
            button.focus_set()
            if action:
                app.after_idle(action)
        return "break"

    def add(label, action):
        item = _action(menu, label, lambda: close(action=action))
        item.pack(fill="x", padx=5, pady=1)
        items.append(item)
        for key, offset in (("<Down>", 1), ("<Up>", -1), ("<Tab>", 1), ("<Shift-Tab>", -1)):
            def move(event, step=offset):
                items[(items.index(event.widget) + step) % len(items)].focus_set()
                return "break"
            item.bind(key, move)
        item.bind("<Escape>", close)

    add("Select single file", app.select_file)
    for folder, kind in [(False, "files"), (True, "folder")]:
        tk.Frame(menu, height=1, bg="#214450").pack(fill="x", padx=12, pady=3)
        for register, mode in [(False, "Verify"), (True, "Register")]:
            add(f"{mode} {kind}…", lambda f=folder, r=register: start(app, f, r))

    menu.update_idletasks()
    width = max(menu.winfo_reqwidth(), button.winfo_width(), 210)
    height = menu.winfo_reqheight()
    right = button.winfo_rootx() - app.winfo_rootx() + button.winfo_width()
    top = button.winfo_rooty() - app.winfo_rooty()
    y = top + button.winfo_height() + 5
    if y + height > app.winfo_height():
        y = max(0, top - height - 5)
    menu.place(x=max(0, right-width), y=y, width=width)
    menu.lift()
    menu.bind("<ButtonPress-1>", close)
    menu.grab_set()
    items[0].focus_set()


def confirm_registration(app, folder, paths):
    panel = _panel(app)
    accepted = False

    def finish(event=None, approve=False):
        nonlocal accepted
        accepted = approve
        panel.grab_release()
        panel.destroy()
        return "break"

    body = tk.Frame(panel, bg=PANEL)
    body.pack(padx=26, pady=22)

    def line(text, color, size, weight="normal"):
        tk.Label(body, text=text, bg=PANEL, fg=color, font=("Segoe UI", size, weight),
                 justify="left", anchor="w", wraplength=460).pack(fill="x", pady=4)

    line("FILEVORYN   /   LOCAL ONLY", ACCENT, 10, "bold")
    line("Register trusted files?", WHITE, 17, "bold")
    line("Includes all subfolders." if folder else f"Selected files: {len(paths)}", ACCENT, 11)
    line("Only register files you trust. Filevoryn saves paths and fingerprints "
         "locally and keeps existing baselines unchanged.", WHITE, 11)
    line(f"Limit: {LIMIT:,} entries. If the scan stops early, some files may "
         "already be registered.", "#ABBFCA", 10)
    row = tk.Frame(body, bg=PANEL)
    row.pack(fill="x", pady=(15, 0))
    cancel = _action(row, "Cancel", finish)
    register = _action(row, "Register", lambda: finish(approve=True), True)
    register.pack(side="right")
    cancel.pack(side="right", padx=10)
    for item, other in ((cancel, register), (register, cancel)):
        item.bind("<Escape>", finish)
        for key in ("<Tab>", "<Shift-Tab>"):
            item.bind(key, lambda e, target=other: (target.focus_set(), "break")[1])
    panel.place(relx=0.5, rely=0.5, anchor="center")
    panel.lift()
    panel.grab_set()
    cancel.focus_set()
    app.wait_window(panel)
    return accepted


def _display_name(path, root=None):
    if root is not None and path != Path(root) and path.is_relative_to(root):
        return str(path.relative_to(root))
    return path.name or "Selected folder"


def start(app, folder, register):
    if app.is_processing:
        return
    if folder:
        chosen = filedialog.askdirectory(parent=app, mustexist=True)
        paths = [chosen] if chosen else []
    else:
        paths = filedialog.askopenfilenames(parent=app)
    if not paths:
        return
    if register and not confirm_registration(app, folder, paths):
        return

    app.is_processing = True
    window = _panel(app)
    window.place(relx=.5, rely=.5, anchor="center")
    bar = tk.Frame(window, bg=PANEL)
    bar.pack(side="bottom", fill="x", padx=16, pady=12)
    close = _action(bar, "Close", window.destroy, True)
    close.pack(side="right")
    close.configure(state="disabled")
    from tkinter import font as tkfont

    title = tk.Label(window, text="File registration" if register else "Integrity check",
                     bg=PANEL, fg=WHITE, font=("Segoe UI", 16, "bold"))
    title.pack(anchor="w", padx=22, pady=(17, 0))
    heading = tk.Label(window, text="Scanning…", fg=ACCENT, bg=PANEL,
                       justify="left", font=("Segoe UI", 11, "bold"))
    heading.pack(anchor="w", padx=22, pady=(3, 12))
    body = tk.Frame(window, bg="#122431")
    body.pack(fill="both", expand=True, padx=18)
    face = tkfont.Font(root=window, family="Segoe UI", size=11)
    output = tk.Text(body, bg="#122431", fg=WHITE, wrap="word", bd=0,
                     highlightthickness=0, padx=14, pady=8, spacing1=6, spacing3=6,
                     font=face, state="disabled", width=1, height=1)
    slider = tk.Scrollbar(body, command=output.yview)
    output.configure(yscrollcommand=slider.set)
    output.pack(side="left", fill="both", expand=True)
    bold = tkfont.Font(root=window, family="Segoe UI", size=11, weight="bold")
    for tag, color in (("ok", "#54E8AB"), ("attention", "#FFBF69"), ("modified", "#FF5C70")):
        output.tag_configure(tag, foreground=color, font=("Segoe UI", 11, "bold"))
    output.tag_configure("note", foreground="#ABC3D0")
    line = face.metrics("linespace") + 12
    width = min(int(app.winfo_width() * .90), max(480, face.measure("0") * 56))
    heading.configure(wraplength=width - 48)
    output.configure(tabs=(max(bold.measure("Already Registered   "), width // 4),))
    window.place_configure(width=width)
    window.lift()
    window.grab_set()

    def fit():
        if not window.winfo_exists():
            return
        # Measure wrapped lines at the actual display scale, without a trailing blank row.
        lines = output.count("1.0", "end-1c", "displaylines")
        count = 1 + (lines[0] if lines else 0)
        cap = max(1, int(app.winfo_height() * .80) - window.winfo_reqheight()
                  + body.winfo_reqheight())
        desired = count * line + 18
        height = min(desired, cap, 10 * line + 18)
        if desired > height or count > 10:
            slider.pack(side="right", fill="y", before=output)
        window.place_configure(height=window.winfo_reqheight() - body.winfo_reqheight() + height)

    def scroll(amount):
        output.yview_scroll(amount, "pages")
        return "break"

    export = _action(bar, "Export CSV", lambda: None)
    export.configure(state="disabled")
    export.pack(side="left", padx=6)
    for child in [output, *bar.winfo_children()]:
        child.bind("<Escape>", lambda event: close.invoke())
        child.bind("<Prior>", lambda event: scroll(-1))
        child.bind("<Next>", lambda event: scroll(1))
    output.focus_set()
    future = app.executor.submit(scan, paths, folder=folder, register=register)

    def finish():
        if not future.done():
            app.after(100, finish)
            return
        app.is_processing = False
        close.configure(state="normal")
        output.configure(state="normal")
        try:
            rows = future.result()
            counts = Counter(rows.values())
            if counts:
                kind = "registration" if register else "verification"
                export.configure(state="normal", command=lambda: save_report(app, export, kind, counts))
            heading.configure(text="  •  ".join(
                f"{key.replace('_', ' ').title()} {n}" for key, n in counts.items()
            ) or "No files found")
            if folder and not register:
                output.insert("end", "Missing files may have moved. Skipped entries can hide changes.", "note")
            for path, status in sorted(rows.items()):
                if output.compare("end-1c", ">", "1.0"):
                    output.insert("end", "\n")
                tag = "ok" if status in {"REGISTERED", "UNCHANGED"} else "attention"
                if status == "MODIFIED":
                    tag = "modified"
                output.insert("end", status.replace("_", " ").title() + "\t", tag)
                output.insert("end", _display_name(path, paths[0] if folder else None))
        except Exception as exc:
            heading.configure(text="Scan incomplete", fg="#FF817A")
            reason = (f"Select fewer than {LIMIT} entries." if isinstance(exc, ValueError)
                      else "Check access, database and key availability.")
            output.insert("end", reason + (" Some files may have been registered." if register else ""))
        finally:
            output.configure(state="disabled")
            window.after_idle(fit)
            app.check_security_status()

    app.after(100, finish)
