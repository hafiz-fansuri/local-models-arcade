import sqlite3
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from documents import Target


class AppFlows(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.root.withdraw()
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        with patch("app.DATA", self.path / "chat.sqlite3"):
            self.ui = app.App(self.root)
        self.addCleanup(self.ui.executor.shutdown)
        self.addCleanup(self.root.destroy)

    def test_locked_history_keeps_draft_and_enables_retry(self):
        self.ui.prompt.insert("1.0", "Explain this")
        with patch.object(self.ui.history, "load", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertEqual(self.ui.send(), "break")
        self.assertIs(self.ui.phase, app.Phase.FAILED)
        self.assertEqual(self.ui.prompt.get("1.0", "end-1c"), "Explain this")
        self.assertEqual(self.ui.send_button.cget("state"), "normal")
        self.assertIsNone(self.ui.pending)

    def test_review_locks_main_window_and_escape_preserves_original(self):
        file = self.path / "test.md"
        file.write_text("original", encoding="utf-8")
        target = Target.read(self.path, file, "note")
        self.ui.review_file(target, "replacement")
        self.assertIs(self.ui.phase, app.Phase.REVIEW)
        self.assertEqual(self.ui.send_button.cget("state"), "disabled")
        review = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        self.root.tk.call(review.protocol("WM_DELETE_WINDOW"))
        self.assertIs(self.ui.phase, app.Phase.READY)
        self.assertEqual(self.ui.send_button.cget("state"), "normal")
        self.assertEqual(file.read_text(encoding="utf-8"), "original")
