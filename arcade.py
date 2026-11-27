"""Animated ASCII characters and the shared local sign-in screen."""

import sqlite3
import tkinter as tk

from accounts import Accounts
from theme import ACCENT, AMBER, BG, BLUE, BORDER, DISPLAY, FONT, MONO, MUTED, PANEL, SURFACE, TEXT

FRAMES = {
    "chat": (
        ("  /\\_/\\  ", " ( o.o ) ", "  > ^ <  "),
        ("  /\\_/\\  ", " ( -.- ) ", "  > ^ <  "),
        ("  /\\_/\\  ", " ( O.O ) ", "  > ~ <  "),
    ),
    "code": (
        ("   _|_   ", "  [o_o]  ", "  /|_|\\  "),
        ("   _|_   ", "  [-_-]  ", "  /|_|\\  "),
        ("   _|*   ", "  [O_O]  ", "  \\|_|/  "),
    ),
}


class Pet(tk.Canvas):
    def __init__(self, parent, motion, *, hero=False, width=118, height=66):
        super().__init__(parent, width=width, height=height, bg=PANEL, highlightthickness=0)
        self.motion = motion
        self.hero = hero
        self.species = "chat"
        self.mode = "idle"
        self.frame = 0
        self.timer = None
        self.bind("<Configure>", lambda event: self.draw())
        self.bind("<Destroy>", self.stop)
        self.tick()

    def stop(self, event=None):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None

    def set_state(self, mode, species=None):
        if species is not None:
            self.species = species
        self.mode = mode
        self.draw()

    def tick(self):
        if self.motion.get() and self.winfo_viewable():
            self.frame += 1
            self.draw()
        self.timer = self.after(210, self.tick)

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 30 or h < 30:
            return
        self.create_rectangle(1, 1, w - 2, h - 2, outline=BORDER)
        frame = self.frame if self.motion.get() else 0
        if self.hero:
            for y in range(8, h - 3, 12):
                self.create_line(3, y, w - 3, y, fill=SURFACE)
            for index in range(22):
                x = 12 + (index * 61 + frame * (1 + index % 3)) % max(1, w - 24)
                y = 11 + (index * 19) % max(1, h - 22)
                self.create_text(x, y, text="+" if index % 5 == 0 else ".", fill=BLUE, font=MONO)
        frames = FRAMES[self.species]
        if self.mode == "busy":
            sprite = frames[2 if frame % 2 else 0]
        else:
            sprite = frames[1 if frame % 12 == 8 else 0]
        offset = (frame % 4 - 2) * (2 if self.hero else 1)
        color = AMBER if self.mode == "error" else ACCENT if self.species == "chat" else BLUE
        if self.hero:
            self.create_rectangle(w / 2 - 81, h / 2 - 47, w / 2 + 81, h / 2 + 44,
                                  fill=PANEL, outline=BORDER)
        self.create_text(w / 2, h / 2 + offset, text="\n".join(sprite),
                         fill=color, font=("Consolas", 19 if self.hero else 12, "bold"))


def arcade_button(parent, text, action, *, primary=False):
    return tk.Button(parent, text=text, command=action, font=("Consolas", 11, "bold"),
                     fg=BG if primary else TEXT, bg=ACCENT if primary else SURFACE,
                     activebackground=BLUE, activeforeground=BG, relief="flat",
                     highlightthickness=1, highlightbackground=BORDER, highlightcolor=BLUE,
                     padx=12, pady=7, cursor="hand2")


class Lobby:
    def __init__(self, root, file, title, on_login, motion=None):
        self.root = root
        self.title = title
        self.on_login = on_login
        self.motion = motion if motion is not None else tk.BooleanVar(root, value=True)
        self.store = Accounts(file)
        root.title(title)
        root.geometry("890x670")
        root.minsize(550, 530)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        self.screen = tk.Frame(root, bg=BG)
        self.screen.pack(fill="both", expand=True)
        self.welcome()

    def reset(self):
        for child in self.screen.winfo_children():
            child.destroy()

    def motion_control(self, parent, art):
        return tk.Checkbutton(parent, text="Animate ASCII art", variable=self.motion, command=art.draw,
                              font=MONO, fg=MUTED, bg=BG, selectcolor=PANEL, activebackground=BG,
                              activeforeground=TEXT, highlightthickness=0)

    def welcome(self):
        self.reset()
        box = tk.Frame(self.screen, bg=BG, padx=32, pady=25)
        box.place(relx=.5, rely=.5, anchor="center", relwidth=.94)
        tk.Label(box, text=self.title.upper(), font=DISPLAY, bg=BG, fg=TEXT).pack(anchor="w")
        tk.Label(box, text="Local AI arcade", font=("Consolas", 12), bg=BG, fg=ACCENT).pack(anchor="w")
        art = Pet(box, self.motion, hero=True, width=410, height=184)
        art.pack(fill="x", pady=(15, 12))
        description = ("View your request history and performance charts." if "Monitor" in self.title else
                       "Chat, attach files, and send drafts to Obsidian or VS Code.")
        tk.Label(box, text=description, font=FONT, fg=MUTED, bg=BG, wraplength=455,
                 justify="left").pack(anchor="w")
        buttons = tk.Frame(box, bg=BG)
        buttons.pack(fill="x", pady=(15, 0))
        start = arcade_button(buttons, "Start", lambda: self.form(not self.store.has_accounts()), primary=True)
        start.pack(side="left")
        start.bind("<Return>", lambda event: start.invoke())
        start.focus_set()
        self.motion_control(buttons, art).pack(side="right")

    def form(self, creating=False):
        self.reset()
        card = tk.Frame(self.screen, bg=PANEL, padx=22, pady=17,
                        highlightthickness=1, highlightbackground=BORDER)
        card.place(relx=.5, rely=.5, anchor="center", width=435)
        title = "Create local account" if creating else "Sign in"
        tk.Label(card, text=title, font=("Consolas", 19, "bold"), fg=TEXT, bg=PANEL).pack(anchor="w")
        first = not self.store.has_accounts()
        detail = ("The first account keeps the existing chat history and request metrics." if first else
                  "Use your Local Models account on this device.")
        tk.Label(card, text=detail, font=FONT, fg=MUTED, bg=PANEL, wraplength=384,
                 justify="left").pack(anchor="w", pady=(2, 11))
        fields = []
        names = [("Username", ""), ("Password", "*")]
        if creating:
            names.append(("Confirm password", "*"))
        for name, mask in names:
            tk.Label(card, text=name, font=MONO, fg=TEXT, bg=PANEL).pack(anchor="w")
            entry = tk.Entry(card, font=FONT, fg=TEXT, bg=SURFACE, insertbackground=TEXT,
                             show=mask, relief="flat", highlightthickness=1,
                             highlightbackground=BORDER, highlightcolor=ACCENT)
            entry.pack(fill="x", ipady=5, pady=(1, 7))
            fields.append(entry)
        feedback = tk.Label(card, text="Password: 10–128 characters." if creating else "",
                            font=MONO, fg=MUTED, bg=PANEL, anchor="w", justify="left", wraplength=384)
        feedback.pack(fill="x", pady=(0, 8))

        def submit(event=None):
            values = [field.get() for field in fields]
            try:
                if creating and values[1] != values[2]:
                    raise ValueError("The passwords do not match.")
                account = (self.store.create(values[0], values[1]) if creating else
                           self.store.login(values[0], values[1]))
                if account is None:
                    raise ValueError("Username or password is incorrect.")
            except (ValueError, sqlite3.Error) as error:
                feedback.configure(text=str(error), fg=AMBER)
                return "break"
            self.screen.destroy()
            self.on_login(account, self.motion)
            return "break"

        row = tk.Frame(card, bg=PANEL)
        row.pack(fill="x")
        arcade_button(row, "Back", self.welcome).pack(side="left")
        arcade_button(row, title, submit, primary=True).pack(side="right")
        if not first:
            other = "Sign in instead" if creating else "Create an account"
            arcade_button(card, other, lambda: self.form(not creating)).pack(anchor="w", pady=(8, 0))
        for entry in fields:
            entry.bind("<Return>", submit)
        fields[0].focus_set()
