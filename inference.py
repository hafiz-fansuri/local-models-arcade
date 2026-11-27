"""Local Ollama inference and conversation storage."""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

CHAT = "qwen3.5:2b-q4_K_M"
CODER = "qwen2.5-coder:3b-instruct-q4_K_M"
DATA = Path(__file__).resolve().parent / "data" / "chat.sqlite3"
CONTEXT = 4096
MAX_INPUT_CHARS = 6500
MAX_HISTORY_TURNS = 4
MAX_REQUESTS = 3


@dataclass
class Usage:
    requests: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    history_turns: int = 0


TOOL = {
    "type": "function",
    "function": {
        "name": "local_time",
        "description": "Read the current date and time on this computer.",
        "parameters": {"type": "object", "properties": {}},
    },
}


def request(endpoint, payload):
    query = Request(
        f"http://127.0.0.1:11434/api/{endpoint}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with build_opener(ProxyHandler({})).open(query, timeout=240) as response:
            return json.load(response)
    except HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise RuntimeError(f"Ollama returned {error.code}: {detail}") from error
    except URLError as error:
        raise RuntimeError(f"Could not reach local Ollama. Open Ollama and retry. {error.reason}") from error


def infer(model, history, prompt, usage=None, *, images=()):
    if model not in (CHAT, CODER):
        raise ValueError("Select a supported local model.")
    if usage is None:
        usage = Usage()
    # shortcut: use a character budget for portable preflight, use model tokenization for exact budgeting.
    start = len(history)
    characters = len(prompt)
    earliest = max(0, len(history) - 2 * MAX_HISTORY_TURNS)
    for index in range(len(history) - 2, earliest - 1, -2):
        characters += len(history[index]["content"]) + len(history[index + 1]["content"])
        if characters > MAX_INPUT_CHARS:
            break
        start = index
    messages = [*history[start:], {"role": "user", "content": prompt}]
    if images:
        messages[-1]["images"] = list(images)
    usage.history_turns = (len(history) - start) // 2
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "keep_alive": "30s",
        "options": {"num_ctx": CONTEXT, "num_predict": 768},
    }
    if model == CHAT:
        payload["tools"] = [TOOL]
        payload["think"] = False

    for round_index in range(MAX_REQUESTS):
        usage.requests += 1
        response = request("chat", payload)
        usage.prompt_tokens += response.get("prompt_eval_count") or 0
        usage.output_tokens += response.get("eval_count") or 0
        answer = response["message"]
        calls = answer.get("tool_calls") or []
        if not calls:
            reply = answer.get("content", "").strip()
            if not reply:
                raise RuntimeError("The model returned an empty response.")
            return reply
        if round_index == MAX_REQUESTS - 1:
            break
        messages.append(answer)
        for call in calls:
            function = call["function"]
            name = function["name"]
            result = "Tool unavailable or invalid arguments."
            if model == CHAT and name == "local_time" and function.get("arguments", {}) == {}:
                usage.tool_calls += 1
                result = datetime.now().astimezone().isoformat(timespec="seconds")
            messages.append({"role": "tool", "tool_name": name, "content": result})
    raise RuntimeError("The model exceeded the tool call limit. Try a shorter request.")


class History:
    def __init__(self, file, account_id=None):
        self.file = file
        self.account_id = account_id
        file.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(file)) as database, database:
            database.execute("BEGIN IMMEDIATE")
            database.execute(
                "CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, name TEXT NOT NULL, "
                "username_key TEXT NOT NULL UNIQUE, salt BLOB NOT NULL, password_hash BLOB NOT NULL)"
            )
            database.execute(
                "CREATE TABLE IF NOT EXISTS turns ("
                "id INTEGER PRIMARY KEY, model TEXT NOT NULL, "
                "prompt TEXT NOT NULL, reply TEXT NOT NULL)"
            )
            database.execute(
                "CREATE TABLE IF NOT EXISTS activity ("
                "id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, model TEXT NOT NULL, "
                "outcome TEXT NOT NULL, elapsed REAL NOT NULL, requests INTEGER NOT NULL, "
                "prompt_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, "
                "tool_calls INTEGER NOT NULL, history_turns INTEGER NOT NULL)"
            )
            for table in ("turns", "activity"):
                columns = {column[1] for column in database.execute(f"PRAGMA table_info({table})")}
                if "account_id" not in columns:
                    database.execute(f"ALTER TABLE {table} ADD COLUMN account_id INTEGER")
            database.execute("CREATE INDEX IF NOT EXISTS turns_by_account ON turns(account_id, model, id)")
            database.execute("CREATE INDEX IF NOT EXISTS activity_by_account ON activity(account_id, id)")

    def load(self, model):
        with closing(sqlite3.connect(self.file, timeout=0.5)) as database:
            rows = database.execute(
                "SELECT prompt, reply FROM turns WHERE account_id IS ? AND model = ? ORDER BY id",
                (self.account_id, model),
            ).fetchall()
        return [
            message
            for prompt, reply in rows
            for message in (
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": reply},
            )
        ]

    def save(self, model, prompt, reply, usage=None, elapsed=0, inference_model=None):
        with closing(sqlite3.connect(self.file)) as database, database:
            database.execute(
                "INSERT INTO turns (model, prompt, reply, account_id) VALUES (?, ?, ?, ?)",
                (model, prompt, reply, self.account_id),
            )
            if usage is not None:
                self._record(database, inference_model or model, usage, elapsed, "success")

    def record_activity(self, model, usage, elapsed, outcome):
        with closing(sqlite3.connect(self.file)) as database, database:
            self._record(database, model, usage, elapsed, outcome)

    def _record(self, database, model, usage, elapsed, outcome):
        database.execute(
            "INSERT INTO activity (timestamp, model, outcome, elapsed, requests, "
            "prompt_tokens, output_tokens, tool_calls, history_turns, account_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().astimezone().isoformat(timespec="seconds"), model, outcome, elapsed,
             usage.requests, usage.prompt_tokens, usage.output_tokens, usage.tool_calls, usage.history_turns,
             self.account_id),
        )

def read_activity(file, limit=100, *, account_id=None):
    with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True, timeout=0.5)) as database:
        database.row_factory = sqlite3.Row
        return database.execute("SELECT * FROM activity WHERE account_id IS ? ORDER BY id DESC LIMIT ?",
                                (account_id, limit)).fetchall()
