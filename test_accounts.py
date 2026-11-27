import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from accounts import Accounts
from inference import CHAT, History, Usage, read_activity


class AccountTests(unittest.TestCase):
    def test_first_account_claims_legacy_rows_and_second_is_isolated(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "chat.sqlite3"
            with closing(sqlite3.connect(file)) as db, db:
                db.execute("CREATE TABLE turns (id INTEGER PRIMARY KEY, model TEXT, prompt TEXT, reply TEXT)")
                db.execute("INSERT INTO turns (model, prompt, reply) VALUES (?, 'old', 'legacy')", (CHAT,))
            History(file).record_activity(CHAT, Usage(), 1, "success")
            accounts = Accounts(file)
            first = accounts.create("Player One", "correct horse 1")
            second = accounts.create("Player Two", "correct horse 2")
            self.assertEqual(accounts.login("player one", "correct horse 1"), first)
            self.assertIsNone(accounts.login("Player One", "wrong password"))
            with self.assertRaisesRegex(ValueError, "already in use"):
                accounts.create("PLAYER ONE", "different password")
            History(file, second.id).save(CHAT, "second", "private", Usage())
            self.assertEqual(History(file, first.id).load(CHAT)[-1]["content"], "legacy")
            self.assertEqual(History(file, second.id).load(CHAT)[-1]["content"], "private")
            self.assertEqual(len(read_activity(file, account_id=first.id)), 1)
            self.assertEqual(len(read_activity(file, account_id=second.id)), 1)
            self.assertEqual(History(file).load(CHAT), [])
            with closing(sqlite3.connect(file)) as db:
                salt, hashed = db.execute("SELECT salt, password_hash FROM accounts WHERE id=?", (first.id,)).fetchone()
            self.assertEqual(len(salt), 16)
            self.assertNotEqual(hashed, b"correct horse 1")
