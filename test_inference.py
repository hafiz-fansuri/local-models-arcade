import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from inference import CHAT, CODER, History, Usage, infer, read_activity


class InferenceTests(unittest.TestCase):
    def test_chat_executes_tool_and_returns_final_response(self):
        call = {"function": {"name": "local_time", "arguments": {}}}
        replies = [
            {"message": {"role": "assistant", "tool_calls": [call]}},
            {"message": {"role": "assistant", "content": "Here is your local time."}},
        ]
        with patch("inference.request", side_effect=replies) as request:
            self.assertEqual(infer(CHAT, [], "What time is it?"), "Here is your local time.")
            payload = request.call_args.args[1]
            self.assertEqual(payload["messages"][-1]["role"], "tool")
            self.assertEqual(payload["messages"][-1]["tool_name"], "local_time")

    def test_persisted_turns_are_per_model(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "chat.sqlite3"
            History(file).save(CHAT, "Hello", "Hi")
            self.assertEqual(History(file).load(CHAT)[-1]["content"], "Hi")
            self.assertEqual(History(file).load(CODER), [])

    def test_usage_includes_each_tool_round_and_keeps_recent_turns(self):
        history = [{"role": role, "content": str(index)} for index in range(12)
                   for role in ("user", "assistant")]
        usage = Usage()
        call = {"function": {"name": "local_time", "arguments": {}}}
        with patch("inference.request", side_effect=[
            {"message": {"role": "assistant", "tool_calls": [call]}, "prompt_eval_count": 12},
            {"message": {"role": "assistant", "content": "Done"}, "prompt_eval_count": 15, "eval_count": 3},
        ]):
            self.assertEqual(infer(CHAT, history, "Time?", usage), "Done")
        self.assertEqual((usage.requests, usage.prompt_tokens, usage.output_tokens, usage.tool_calls), (2, 27, 3, 1))
        self.assertEqual(usage.history_turns, 4)

    def test_success_and_failure_metrics_preserve_existing_history(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "chat.sqlite3"
            history = History(file)
            history.save(CHAT, "Existing prompt", "Existing reply")
            history.save(CHAT, "New prompt", "New reply", Usage(prompt_tokens=20), 0.4)
            history.record_activity(CODER, Usage(), 0.1, "server")
            rows = read_activity(file)
            self.assertEqual([row["outcome"] for row in rows], ["server", "success"])
            self.assertEqual(rows[1]["prompt_tokens"], 20)
            self.assertEqual(len(history.load(CHAT)), 4)


if __name__ == "__main__":
    unittest.main()
