"""Separate, read-only SQLite dashboard for local inference activity."""

import sqlite3
import tkinter as tk
from datetime import datetime
from statistics import median
from tkinter import ttk

from arcade import Lobby, Pet, arcade_button
from inference import CHAT, DATA, read_activity
from theme import ACCENT, AMBER, BG, BLUE, BORDER, DISPLAY, FONT, MONO, MUTED, PANEL, SURFACE, TEXT


def series(canvas, rows, mode):
    """Redraw latency, token history, or outcome mix from the current window."""
    canvas.delete("all")
    width = canvas.winfo_width()
    height = canvas.winfo_height()
    if width < 70 or height < 50:
        return
    if not rows:
        canvas.create_text(width / 2, height / 2, text="No requests in this window",
                           fill=MUTED, font=MONO)
        return
    if mode == "outcomes":
        counts = (
            (sum(row["outcome"] == "success" for row in rows), "Chat", ACCENT),
            (sum(row["outcome"] == "draft" for row in rows), "File draft", BLUE),
            (sum(row["outcome"] not in ("success", "draft") for row in rows), "Failed", AMBER),
        )
        for index, (count, name, color) in enumerate(counts):
            y = 17 + index * (height - 12) / 3
            canvas.create_text(11, y, text=name, fill=TEXT, anchor="w", font=MONO)
            canvas.create_text(width - 11, y, text=str(count), fill=TEXT, anchor="e", font=MONO)
            canvas.create_rectangle(11, y + 10, width - 11, y + 16, fill=SURFACE, outline="")
            if count:
                canvas.create_rectangle(11, y + 10, 11 + (width - 22) * count / len(rows), y + 16,
                                        fill=color, outline="")
        return

    latency = mode == "latency"
    first = "elapsed" if latency else "prompt_tokens"
    ordered = list(reversed(rows[:24]))
    cap = max(1, max(row[first] + (0 if latency else row["output_tokens"]) for row in ordered))
    left, right, top, bottom = 43, width - 12, 12, height - 24
    for fraction in (0, .5, 1):
        y = bottom - (bottom - top) * fraction
        canvas.create_line(left, y, right, y, fill=BORDER, dash=(3, 4))
        value = cap * fraction
        canvas.create_text(left - 5, y, anchor="e", text=f"{value:.0f}s" if latency else f"{value:.0f}",
                           font=MONO, fill=MUTED)
    step = (right - left) / len(ordered)
    previous = None
    for index, row in enumerate(ordered):
        x = left + step * (index + .5)
        y = bottom - (bottom - top) * row[first] / cap
        if latency:
            if previous:
                canvas.create_line(*previous, x, y, fill=ACCENT, width=2)
            color = ACCENT if row["outcome"] in ("success", "draft") else AMBER
            canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline="")
            previous = x, y
        else:
            half = min(12, step * .30)
            end = y - (bottom - top) * row["output_tokens"] / cap
            canvas.create_rectangle(x - half, y, x + half, bottom, fill=BLUE, outline="")
            if row["output_tokens"]:
                canvas.create_rectangle(x - half, end, x + half, y, fill=ACCENT, outline="")
    canvas.create_text(left, height - 9, anchor="w", text="Older", fill=MUTED, font=MONO)
    canvas.create_text(right, height - 9, anchor="e", text="Latest", fill=MUTED, font=MONO)


def build(root, account, motion, sign_out):
    root.title("Local Models Monitor")
    root.geometry("1150x745")
    root.minsize(795, 585)
    root.configure(bg=BG)

    main = tk.Frame(root, bg=BG, padx=22, pady=18)
    main.pack(fill="both", expand=True)
    header = tk.Frame(main, bg=BG)
    header.pack(fill="x", pady=(0, 13))
    left = tk.Frame(header, bg=BG)
    left.pack(side="left")
    tk.Label(left, text="LOCAL MODELS MONITOR", font=DISPLAY, fg=TEXT, bg=BG).pack(anchor="w")
    live = tk.Label(left, text=f"{account.name}   /   SQLite activity", font=MONO, fg=MUTED, bg=BG)
    live.pack(anchor="w", pady=(2, 0))
    timer = None

    def leave():
        if timer is not None:
            main.after_cancel(timer)
        main.destroy()
        sign_out(motion)

    arcade_button(header, "Sign out", leave).pack(side="right")
    sprite = Pet(header, motion, width=100, height=56)
    sprite.set_state("idle", "code")
    sprite.pack(side="right", padx=8)
    tk.Checkbutton(header, text="Animation", variable=motion, command=sprite.draw, font=MONO,
                   bg=BG, activebackground=BG, fg=MUTED, activeforeground=TEXT,
                   selectcolor=PANEL).pack(side="right")

    summary = tk.Frame(main, bg=BG)
    summary.pack(fill="x", pady=(0, 16))
    values = []
    for title in ("Attempts", "Success rate", "Median latency", "Input tokens", "Output tokens"):
        card = tk.Frame(summary, bg=PANEL, padx=13, pady=10,
                        highlightthickness=1, highlightbackground=BORDER)
        card.pack(side="left", fill="both", expand=True, padx=(0, 4))
        tk.Label(card, text=title.upper(), font=MONO, bg=PANEL, fg=MUTED).pack(anchor="w")
        value = tk.Label(card, text="—", font=("Consolas", 22, "bold"), bg=PANEL, fg=ACCENT)
        value.pack(anchor="w")
        values.append(value)

    chart_row = tk.Frame(main, bg=BG)
    chart_row.pack(fill="x", pady=(0, 15))
    charts = {}
    chart_rows = []
    for index, (key, title, subtitle) in enumerate((
        ("latency", "Response latency", "Last 24 attempts · seconds"),
        ("tokens", "Token use", "Last 24 · blue input / green output"),
        ("outcomes", "Request outcomes", "Last 100 attempts"),
    )):
        chart_row.grid_columnconfigure(index, weight=1, uniform="chart")
        card = tk.Frame(chart_row, bg=PANEL, padx=10, pady=8,
                        highlightthickness=1, highlightbackground=BORDER)
        card.grid(row=0, column=index, sticky="ew", padx=(0, 6))
        tk.Label(card, text=title, font=("Segoe UI", 12, "bold"), fg=TEXT, bg=PANEL).pack(anchor="w")
        tk.Label(card, text=subtitle, font=("Segoe UI", 9), fg=MUTED, bg=PANEL).pack(anchor="w")
        canvas = tk.Canvas(card, width=205, height=128, bg=PANEL, highlightthickness=0)
        canvas.pack(fill="x")
        canvas.bind("<Configure>", lambda event, key=key: series(event.widget, chart_rows, key))
        charts[key] = canvas

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                    font=FONT, rowheight=27, borderwidth=0)
    style.configure("Treeview.Heading", background=BG, foreground=TEXT, font=FONT)
    style.map("Treeview", background=[("selected", SURFACE)], foreground=[("selected", TEXT)])
    columns = (("Time", 96), ("Model", 86), ("Result", 110), ("Latency", 82),
               ("Input", 70), ("Output", 70), ("API calls", 82), ("Tools", 62), ("History", 78))
    table_frame = tk.Frame(main, bg=BG)
    table_frame.pack(fill="both", expand=True)
    tk.Label(table_frame, text="Recent requests", font=("Segoe UI", 12, "bold"),
             fg=TEXT, bg=BG).pack(side="top", anchor="w", pady=(0, 5))
    table = ttk.Treeview(table_frame, columns=[title for title, _ in columns], show="headings", height=5)
    scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    table.pack(side="left", fill="both", expand=True)
    for title, width in columns:
        table.heading(title, text=title)
        table.column(title, width=width, minwidth=58, anchor="w")
    status = tk.StringVar()
    tk.Label(main, textvariable=status, font=FONT, fg=MUTED, bg=BG).pack(anchor="w", pady=(8, 0))
    last_id = None

    def refresh():
        nonlocal last_id, timer
        try:
            rows = read_activity(DATA, account_id=account.id)
        except sqlite3.Error as error:
            status.set("Open Local Models to initialize monitoring." if not DATA.exists()
                       or "no such table" in str(error) else f"Could not read metrics: {error}")
        else:
            live.configure(text=f"{account.name}   /   refreshed {datetime.now():%H:%M:%S}")
            status.set("Latency includes local file extraction and routing. History counts previous turns sent."
                       if rows else "Send a message in Local Models to collect your first metrics.")
            newest = rows[0]["id"] if rows else 0
            if newest != last_id:
                last_id = newest
                chart_rows[:] = rows
                for key, canvas in charts.items():
                    series(canvas, chart_rows, key)
                successful = [row["elapsed"] for row in rows if row["outcome"] in ("success", "draft")]
                metrics = (len(rows), f"{len(successful) / len(rows):.0%}" if rows else "—",
                           f"{median(successful):.1f}s" if successful else "—",
                           f'{sum(row["prompt_tokens"] for row in rows):,}' if rows else "—",
                           f'{sum(row["output_tokens"] for row in rows):,}' if rows else "—")
                for label, value in zip(values, metrics):
                    label.configure(text=value)
                table.delete(*table.get_children())
                for row in rows:
                    table.insert("", "end", values=(
                        row["timestamp"][11:19], "Chat" if row["model"] == CHAT else "Coding",
                        row["outcome"], f'{row["elapsed"]:.2f}s', row["prompt_tokens"],
                        row["output_tokens"], row["requests"], row["tool_calls"], row["history_turns"],
                    ))
        timer = main.after(3000, refresh)

    refresh()
    return main


def launch(root, motion=None):
    Lobby(root, DATA, "Local Models Monitor",
          lambda account, preference: build(root, account, preference, lambda setting: launch(root, setting)),
          motion)


def main():
    root = tk.Tk()
    launch(root)
    root.mainloop()


if __name__ == "__main__":
    main()
