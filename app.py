"""Windows desktop interface for locally hosted Ollama models."""

import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from enum import Enum, auto
from pathlib import Path
from queue import Empty, SimpleQueue
from sqlite3 import Error as DatabaseError
from time import perf_counter
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from inference import CHAT, CODER, DATA, MAX_INPUT_CHARS, History, Usage, infer
from documents import draft, resolve_route, route
from attachments import MAX_FILES, prepare
from arcade import Lobby, Pet, arcade_button
from theme import ACCENT, AMBER, BG, BORDER, DISPLAY, FONT, MONO, MUTED, PANEL, SURFACE, TEXT


class Phase(Enum):
    READY = auto()
    GENERATING = auto()
    REVIEW = auto()
    FAILED = auto()


class App:
    def __init__(self, root, account=None, motion=None, sign_out=None):
        self.root = root
        self.history = History(DATA, account.id if account else None)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.model = CHAT
        self.pending = None
        self.phase = Phase.READY
        self.worker_models = SimpleQueue()
        self.attachments = []
        self.motion = motion if motion is not None else tk.BooleanVar(root, value=True)
        self.has_sign_out = sign_out is not None

        root.title("Local Models")
        root.geometry("960x735")
        root.minsize(565, 525)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)

        main = tk.Frame(root, bg=BG, padx=24, pady=20)
        main.pack(fill="both", expand=True)
        header = tk.Frame(main, bg=BG)
        header.pack(fill="x")
        tk.Label(header, text="LOCAL MODELS", font=DISPLAY,
                 fg=TEXT, bg=BG).pack(side="left")
        if sign_out is not None:
            def leave():
                if not self.busy:
                    self.executor.shutdown(wait=False)
                    main.destroy()
                    sign_out(self.motion)
            self.sign_out_button = arcade_button(header, "Sign out", leave)
            self.sign_out_button.pack(side="right")
        tk.Label(header, text=account.name if account else "Local session", font=MONO,
                 fg=ACCENT, bg=BG).pack(side="right", padx=(6, 8))

        row = tk.Frame(main, bg=BG)
        row.pack(fill="x", pady=(12, 8))
        self.tabs = {}
        for title, tag in (("Chat + tools", CHAT), ("Coding", CODER)):
            button = arcade_button(row, title, lambda model=tag: self.switch(model))
            button.pack(side="left", padx=(0, 8))
            self.tabs[tag] = button

        self.model_label = tk.Label(row, font=MONO, fg=MUTED, bg=BG)
        self.model_label.pack(side="left", padx=(4, 0))
        companion = tk.Frame(main, bg=PANEL, padx=8, pady=5,
                             highlightthickness=1, highlightbackground=BORDER)
        companion.pack(fill="x", pady=(0, 8))
        self.pet = Pet(companion, self.motion)
        self.pet.pack(side="left")
        pet_text = tk.Frame(companion, bg=PANEL)
        pet_text.pack(side="left", padx=10)
        self.pet_name = tk.Label(pet_text, font=("Consolas", 12, "bold"), fg=TEXT, bg=PANEL)
        self.pet_name.pack(anchor="w")
        self.pet_status = tk.Label(pet_text, font=MONO, fg=MUTED, bg=PANEL)
        self.pet_status.pack(anchor="w")
        tk.Checkbutton(companion, text="Animation", variable=self.motion, command=self.pet.draw,
                       font=MONO, fg=MUTED, bg=PANEL, selectcolor=BG, activebackground=PANEL,
                       activeforeground=TEXT).pack(side="right")
        self.transcript = ScrolledText(main, height=5, font=FONT, wrap="word", bg=PANEL, fg=TEXT,
                                       padx=18, pady=14, relief="flat", state="disabled",
                                       highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        self.transcript.pack(fill="both", expand=True)
        self.transcript.tag_configure("label", foreground=ACCENT, font=("Segoe UI", 11, "bold"))
        composer = tk.Frame(main, bg=SURFACE, padx=12, pady=10,
                            highlightthickness=1, highlightbackground=BORDER)
        composer.pack(fill="x", pady=(12, 0))
        tk.Label(composer, text="Message", font=("Segoe UI", 10, "bold"), fg=TEXT,
                 bg=SURFACE).pack(anchor="w")
        self.prompt = tk.Text(composer, height=3, font=FONT, wrap="word", bg=SURFACE, fg=TEXT,
                              insertbackground=TEXT, padx=2, pady=5, relief="flat")
        self.prompt.pack(fill="x", pady=(2, 4))
        self.prompt.bind("<Return>", self.send)
        self.prompt.bind("<Shift-Return>", lambda event: None)
        self.prompt.bind("<Control-Return>", self.send)

        footer = tk.Frame(composer, bg=SURFACE)
        footer.pack(fill="x")
        self.attach_button = arcade_button(footer, "Attach File", self.attach)
        self.attach_button.pack(side="left")
        self.clear_button = tk.Button(footer, text="Clear", font=FONT, fg=MUTED, bg=SURFACE,
                                      relief="flat", padx=8, command=self.clear_attachments)
        self.attachment_label = tk.Label(composer, font=MONO, fg=MUTED, bg=SURFACE,
                                         anchor="w", justify="left", wraplength=485)
        self.attachment_label.pack(fill="x", pady=(5, 0))
        self.status = tk.StringVar()
        tk.Label(main, textvariable=self.status, font=MONO, fg=MUTED, bg=BG, anchor="w",
                 wraplength=490, justify="left").pack(fill="x", pady=(7, 0))
        self.send_button = arcade_button(footer, "Enter", self.send, primary=True)
        self.send_button.pack(side="right")
        self.switch(CHAT)
        self.prompt.focus_set()

    def attach(self):
        if self.busy:
            return
        files = filedialog.askopenfilenames(parent=self.root, title="Attach local files",
                                            filetypes=[("All files", "*.*")])
        if files:
            selected = list(dict.fromkeys([*self.attachments, *(Path(file) for file in files)]))
            self.attachments = selected[:MAX_FILES]
            self.show_attachments()
            if len(selected) > MAX_FILES:
                self.status.set(f"Attached the first {MAX_FILES} files. Clear them to choose another set.")

    def clear_attachments(self):
        if self.busy:
            return
        self.attachments.clear()
        self.show_attachments()

    def show_attachments(self):
        if self.attachments:
            names = " · ".join(path.name for path in self.attachments)
            self.attachment_label.configure(text=f"{len(self.attachments)} attached: {names}")
            self.clear_button.pack(side="left", padx=(5, 0))
        else:
            self.attachment_label.configure(text="Text, images, documents and spreadsheets")
            self.clear_button.pack_forget()

    def switch(self, model):
        if self.busy:
            return
        self.model = model
        for tag, button in self.tabs.items():
            selected = tag == model
            button.configure(bg=ACCENT if selected else PANEL, fg=BG if selected else TEXT)
        self.model_label.configure(text="Qwen 3.5 · 2B" if model == CHAT else "Qwen Coder · 3B")
        self.show_attachments()
        self.set_phase(Phase.READY, "Enter to send · Shift+Enter for a new line")
        history = self.read_history()
        self.render(history if history is not None else [])

    @property
    def busy(self):
        return self.phase in (Phase.GENERATING, Phase.REVIEW)

    def read_history(self):
        try:
            return self.history.load(self.model)
        except DatabaseError as error:
            self.set_phase(Phase.FAILED, f"Could not read chat history. Retry when SQLite is available. {error}")
            return None

    def render(self, history):
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        if not history:
            self.transcript.insert("end", "Start with a message\n", "label")
            self.transcript.insert("end", "Attach a file to summarize, analyze, or use as context.")
        for message in history:
            label = "You" if message["role"] == "user" else "Assistant"
            self.transcript.insert("end", label + "\n", "label")
            self.transcript.insert("end", message["content"] + "\n\n")
        self.transcript.see("end")
        self.transcript.configure(state="disabled")

    def send(self, event=None):
        prompt = self.prompt.get("1.0", "end-1c").strip()
        if self.busy or not prompt:
            return "break"
        if len(prompt) > MAX_INPUT_CHARS:
            self.status.set(f"Use a message under {MAX_INPUT_CHARS:,} characters for this context size.")
            return "break"
        history = self.read_history()
        if history is None:
            return "break"
        self.render([*history, {"role": "user", "content": prompt}])
        self.set_phase(Phase.GENERATING, "Working on your request locally…")
        self.pending = self.executor.submit(self.generate, self.model, history, prompt, tuple(self.attachments))
        self.root.after(100, self.finish)
        return "break"

    def generate(self, model, history, prompt, files=()):
        usage = Usage()
        started = perf_counter()
        target = None
        transcript_model = model
        try:
            decision = route(prompt, usage)
            if decision is not None:
                target = resolve_route(decision, prompt)
            available = min(4000, MAX_INPUT_CHARS - len(prompt) - (len(target.text) if target else 0) - 180)
            context = prepare(files, available)
            request_prompt = context.prompt(prompt)
            if decision is None:
                if context.images:
                    model = CHAT
                self.worker_models.put(model)
                reply = infer(model, history, request_prompt, usage, images=context.images)
            else:
                model = CHAT if target.kind == "note" or context.images else CODER
                self.worker_models.put(model)
                reply = draft(target, request_prompt, usage, images=context.images)
                if target.original is None:
                    target.save(reply)
        except Exception as error:
            try:
                self.history.record_activity(model, usage, perf_counter() - started, type(error).__name__)
            except DatabaseError as storage_error:
                error.add_note(f"Could not record failure metrics: {storage_error}")
            raise

        if target is not None:
            try:
                self.history.record_activity(model, usage, perf_counter() - started, "draft")
            except DatabaseError:
                pass
            return reply, None, target

        try:
            self.history.save(transcript_model, prompt, reply, usage, perf_counter() - started, model)
        except DatabaseError as error:
            return reply, f"Response received. Could not save to SQLite: {error}", None
        return reply, None, None

    def finish(self):
        try:
            model = self.worker_models.get_nowait()
        except Empty:
            pass
        else:
            self.show_companion(self.phase, model)
        if not self.pending.done():
            self.root.after(100, self.finish)
            return
        pending = self.pending
        self.pending = None
        try:
            reply, save_error, target = pending.result()
        except Exception as error:
            self.set_phase(Phase.FAILED, str(error)[:280])
        else:
            if target is not None and target.original is None:
                editor = "Obsidian" if target.kind == "note" else "VS Code"
                self.set_phase(Phase.READY, f"Saved {target.path.name} · {editor}")
                self.prompt.delete("1.0", "end")
                self.transcript.configure(state="normal")
                self.transcript.insert("end", "Saved file\n", "label")
                self.transcript.insert("end", str(target.path) + "\n\n")
                self.transcript.see("end")
                self.transcript.configure(state="disabled")
                try:
                    target.open_editor()
                except OSError:
                    self.status.set(f"Saved {target.path.name}. Could not open {editor} automatically.")
            elif target is not None:
                self.review_file(target, reply)
                return
            elif save_error:
                self.transcript.configure(state="normal")
                self.transcript.insert("end", "Assistant · unsaved\n", "label")
                self.transcript.insert("end", reply + "\n\n")
                self.transcript.see("end")
                self.transcript.configure(state="disabled")
                self.set_phase(Phase.FAILED, save_error)
            else:
                self.set_phase(Phase.READY, "Saved on this device")
                self.prompt.delete("1.0", "end")
                history = self.read_history()
                if history is None:
                    self.transcript.configure(state="normal")
                    self.transcript.insert("end", "Assistant\n", "label")
                    self.transcript.insert("end", reply + "\n\n")
                    self.transcript.see("end")
                    self.transcript.configure(state="disabled")
                else:
                    self.render(history)
        self.prompt.focus_set()

    def review_file(self, target, reply):
        self.set_phase(Phase.REVIEW, "Review the proposed file before saving.")
        review = tk.Toplevel(self.root, bg=BG)
        review.title("Review file draft")
        review.geometry("790x550")
        review.minsize(520, 340)
        review.transient(self.root)
        review.grab_set()
        main = tk.Frame(review, bg=BG, padx=16, pady=14)
        main.pack(fill="both", expand=True)
        tk.Label(main, text=str(target.path), font=FONT, fg=TEXT, bg=BG,
                 wraplength=720, justify="left").pack(anchor="w", pady=(0, 8))
        tabs = ttk.Notebook(main)
        tabs.pack(fill="both", expand=True)

        views = [("Proposed contents", reply)]
        if target.original is not None:
            views.insert(0, ("Changes", target.preview(reply)))
        for name, content in views:
            view = ScrolledText(tabs, font=FONT, bg=PANEL, fg=TEXT, wrap="none", padx=10, pady=8)
            view.insert("1.0", content)
            view.configure(state="disabled")
            tabs.add(view, text=name)

        footer = tk.Frame(main, bg=BG)
        footer.pack(fill="x", pady=(10, 0))
        open_after = tk.BooleanVar(value=True)
        editor = "Obsidian" if target.kind == "note" else "VS Code"
        ttk.Checkbutton(footer, text=f"Open in {editor} after saving", variable=open_after).pack(side="left")

        def discard():
            review.destroy()
            self.set_phase(Phase.READY, "Draft discarded. No file was written.")
            self.prompt.focus_set()

        def save():
            try:
                target.save(reply)
            except (OSError, ValueError) as error:
                messagebox.showerror("Could not save draft", str(error), parent=review)
                return
            review.destroy()
            self.set_phase(Phase.READY, f"Saved {target.path.name}")
            self.prompt.delete("1.0", "end")
            self.prompt.focus_set()
            if open_after.get():
                try:
                    target.open_editor()
                except OSError:
                    self.status.set(f"Saved {target.path.name}. Could not open {editor} automatically.")

        tk.Button(footer, text="Save file", font=FONT, bg=ACCENT, fg=BG, command=save,
                  relief="flat", padx=12).pack(side="right")
        cancel = ttk.Button(footer, text="Discard", command=discard)
        cancel.pack(side="right", padx=8)
        cancel.focus_set()
        review.protocol("WM_DELETE_WINDOW", discard)
        review.bind("<Escape>", lambda event: discard())

    def set_phase(self, phase, message):
        self.phase = phase
        self.status.set(message)
        state = "disabled" if self.busy else "normal"
        self.send_button.configure(state=state)
        self.prompt.configure(state=state)
        self.attach_button.configure(state=state)
        self.clear_button.configure(state=state)
        if self.has_sign_out:
            self.sign_out_button.configure(state=state)
        for button in self.tabs.values():
            button.configure(state=state)
        self.show_companion(phase, self.model)

    def show_companion(self, phase, model):
        species = "chat" if model == CHAT else "code"
        mode, label = {
            Phase.READY: ("idle", "Ready for a message"),
            Phase.GENERATING: ("busy", "Working locally…"),
            Phase.REVIEW: ("idle", "Waiting for your review"),
            Phase.FAILED: ("error", "Request needs attention"),
        }[phase]
        self.pet.set_state(mode, species)
        self.pet_name.configure(text="Qwen 3.5 companion" if species == "chat" else "Qwen Coder companion")
        self.pet_status.configure(text=label, fg=AMBER if phase is Phase.FAILED else MUTED)

    def close(self):
        if self.busy:
            self.status.set("Finish reviewing the file first." if self.phase is Phase.REVIEW
                            else "Wait for the current response before closing.")
            return
        self.executor.shutdown(wait=False)
        self.root.destroy()


def launch(root, motion=None):
    Lobby(root, DATA, "Local Models",
          lambda account, preference: App(root, account, preference, lambda setting: launch(root, setting)),
          motion)


if __name__ == "__main__":
    window = tk.Tk()
    launch(window)
    window.mainloop()
