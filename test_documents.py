import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from documents import Target, draft, route, resolve_route
from inference import CODER, Usage


class DocumentTests(unittest.TestCase):
    def test_preview_does_not_write_and_save_preserves_newlines(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            file = root / "note.md"
            file.write_bytes(b"before\r\n")
            target = Target.read(root, file, "note")
            self.assertEqual(target.text, "before\n")
            self.assertIn("+after", target.preview("after\n"))
            self.assertEqual(file.read_bytes(), b"before\r\n")
            target.save("after\n")
            self.assertEqual(file.read_bytes(), b"after\r\n")

    def test_save_refuses_stale_or_outside_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            file = root / "sample.py"
            target = Target.read(root, file, "code")
            file.write_text("external edit", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed"):
                target.save("replacement")
            self.assertEqual(file.read_text(encoding="utf-8"), "external edit")
            for path in (root.parent / "outside.py", root / ".git" / "config", root / "NUL.txt"):
                with self.assertRaises(ValueError):
                    Target.read(root, path, "code")

    def test_project_draft_uses_coder_and_rejects_truncation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = Target.read(root, root / "new.py", "code")
            with patch("documents.request", return_value={
                "message": {"content": "```python\nprint(43)\n```"}, "done_reason": "stop",
            }) as api:
                self.assertEqual(draft(target, "Print a number.", Usage()), "print(43)\n")
                self.assertEqual(api.call_args.args[1]["model"], CODER)
            with patch("documents.request", return_value={"done_reason": "length"}):
                with self.assertRaisesRegex(ValueError, "output limit"):
                    draft(target, "Print a number.", Usage())
            self.assertFalse(target.path.exists())

    def test_router_skips_general_chat_and_uses_model_for_write_requests(self):
        with patch("documents.request", return_value={
            "message": {"content": '{"kind":"note","path":"Meeting summary.md","operation":"create"}'},
        }) as api:
            self.assertIsNone(route("How do I save a file in Obsidian?", Usage()))
            api.assert_not_called()
            decision = route("Create a note in my vault about the meeting.", Usage())
            self.assertEqual(decision, ("note", "Meeting summary.md", "create"))

    def test_router_never_overwrites_existing_files_as_new_drafts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            file = root / "existing.md"
            file.write_text("Existing note", encoding="utf-8")
            with patch("documents.VAULT", root):
                with self.assertRaisesRegex(ValueError, "already exists"):
                    resolve_route(("note", "existing.md", "create"), "Create existing.md")
                with self.assertRaisesRegex(ValueError, "exact path"):
                    resolve_route(("note", "existing.md", "edit"), "Edit the meeting note")
                approved_target = resolve_route(("note", "existing.md", "edit"), "Edit existing.md")
                self.assertEqual(approved_target.text, "Existing note")

    def test_explicit_filename_takes_priority_over_model_suggestion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch("documents.PROJECT", root):
                target = resolve_route(
                    ("code", "", "create"),
                    "Write a VS Code file named connection_check.test.py containing a function.",
                )
                self.assertEqual(target.path, root / "connection_check.test.py")

    def test_unnamed_coding_question_never_enters_file_routing(self):
        with patch("documents.request", return_value={
            "message": {"content": '{"kind":"code","path":"","operation":"create"}'},
        }) as api:
            for prompt in ("Write Python code to read a CSV.", "Create a small Python script that adds two numbers.",
                           "Fix this Python function: def f(): return missing",
                           "Write a function that reads a CSV file named inventory.csv in chat.",
                           "Write a function to parse a CSV file."):
                self.assertIsNone(route(prompt, Usage()))
            api.assert_not_called()

    def test_explicit_new_file_without_routed_name_gets_free_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "draft.py").write_text("keep this", encoding="utf-8")
            with patch("documents.PROJECT", root):
                target = resolve_route(("code", "", "create"), "Create a Python file in VS Code.")
                self.assertEqual(target.path, root / "draft-2.py")

    def test_explicit_positional_filename_beats_router_suggestion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            existing = root / "parser.py"
            existing.write_text("original", encoding="utf-8")
            with patch("documents.PROJECT", root):
                target = resolve_route(("code", "wrong.py", "edit"), "Edit parser.py to fix the typo")
            self.assertEqual(target.path, existing)
