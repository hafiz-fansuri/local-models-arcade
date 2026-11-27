"""Device-local accounts and password verification."""

import hashlib
import hmac
import secrets
import sqlite3
from contextlib import closing
from dataclasses import dataclass

from inference import History


@dataclass(frozen=True)
class Account:
    id: int
    name: str


def password_hash(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=1,
                          maxmem=64 * 1024**2, dklen=32)


class Accounts:
    def __init__(self, file):
        self.file = file
        History(file)

    def has_accounts(self):
        with closing(sqlite3.connect(self.file)) as db:
            return db.execute("SELECT EXISTS(SELECT 1 FROM accounts)").fetchone()[0] == 1

    def create(self, name, password):
        name = name.strip()
        if not 2 <= len(name) <= 32 or not name.isprintable():
            raise ValueError("Use a username with 2 to 32 visible characters.")
        if not 10 <= len(password) <= 128:
            raise ValueError("Use a password with 10 to 128 characters.")
        salt = secrets.token_bytes(16)
        digest = password_hash(password, salt)
        with closing(sqlite3.connect(self.file)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            first = not db.execute("SELECT 1 FROM accounts LIMIT 1").fetchone()
            try:
                cursor = db.execute(
                    "INSERT INTO accounts (name, username_key, salt, password_hash) VALUES (?, ?, ?, ?)",
                    (name, name.casefold(), salt, digest),
                )
            except sqlite3.IntegrityError as error:
                raise ValueError("That username is already in use.") from error
            if first:
                db.execute("UPDATE turns SET account_id = ? WHERE account_id IS NULL", (cursor.lastrowid,))
                db.execute("UPDATE activity SET account_id = ? WHERE account_id IS NULL", (cursor.lastrowid,))
            return Account(cursor.lastrowid, name)

    def login(self, name, password):
        if len(password) > 128:
            return None
        with closing(sqlite3.connect(self.file)) as db:
            row = db.execute("SELECT id, name, salt, password_hash FROM accounts WHERE username_key = ?",
                             (name.strip().casefold(),)).fetchone()
        supplied = password_hash(password, row[2] if row else bytes(16))
        if row and hmac.compare_digest(supplied, row[3]):
            return Account(row[0], row[1])
        return None
