"""Run with python3 -m unittest discover -s tests -v. No sockets or credentials needed."""
import io
import json
import os
import tempfile
import unittest
from http.client import HTTPResponse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from app import Handler, notebook
from coach.questions import DEFAULT, local_sheet


class Client:
    """Use the actual HTTP handler with in-memory request and response streams."""

    def __init__(self, db):
        self.server = SimpleNamespace(server_port=8765, db=db)

    def makefile(self, *args):
        return io.BytesIO(self.data)

    def sendall(self, data):
        self.output.extend(data)

    def call(self, endpoint, body=None, host="127.0.0.1:8765"):
        method = "GET" if body is None else "POST"
        encoded = json.dumps(body).encode() if body is not None else b""
        self.data = (f"{method} {endpoint} HTTP/1.0\r\nHost: {host}\r\n"
                     f"Content-Type: application/json\r\nContent-Length: {len(encoded)}\r\n\r\n").encode() + encoded
        self.output = bytearray()
        with patch.object(Handler, "log_message"):
            Handler(self, ("127.0.0.1", 1234), self.server)
        self.data = self.output
        response = HTTPResponse(self)
        response.begin()
        payload = response.read()
        if response.getheader("Content-Type", "").startswith("application/json"):
            payload = json.loads(payload)
        return response.status, payload


class Practice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sample.db"
        notebook.initialize(self.path)
        self.client = Client(self.path)
        self.draft = self.api("admin")["sheet"]
        self.sid = self.draft["id"]

    def api(self, route, expected=200, **data):
        code, result = self.client.call("/api/" + route, data)
        self.assertEqual(code, expected, result)
        return result

    def publish(self):
        self.api("save", **self.draft, publish=True)

    def event(self, pos, version, kind, token=None, **data):
        return self.api("event", id=self.sid, pos=pos, version=version, type=kind,
                        token=token or str(uuid4()), **data)

    def test_http_and_publishing(self):
        for name in ("admin", "review", "study", "main.js", "style.css"):
            self.assertEqual(self.client.call("/" + name)[0], 200)
        self.assertEqual(self.client.call("/../app.py")[0], 404)
        self.assertEqual(self.client.call("/admin", host="other.example")[0], 403)
        self.assertIsNone(self.api("study")["sheet"])
        self.api("study", expected=400, id=self.sid)
        self.publish()
        self.api("save", expected=400, **self.draft)
        item = self.api("study")["sheet"]["items"][1]
        self.assertNotIn("solution", item)
        self.assertNotIn("answer", item)
        self.assertEqual(item["hints"], [])
        self.assertNotIn("168", json.dumps(item))

    def test_replay_and_next_draft(self):
        self.publish()
        self.event(1, 0, "stroke", points=[[.1, .3], [.2, .4]], tool="pen")
        self.event(1, 1, "stroke", points=[[.2, .4]], tool="eraser")
        self.event(1, 2, "undo")
        self.event(1, 3, "draft", note="96 ÷ 4", answer="24")
        first = self.event(1, 4, "hint", token="step1")
        self.assertEqual(first, self.event(1, 4, "hint", token="step1"))
        self.assertEqual(len(first["hints"]), 1)
        self.event(1, 5, "hint")
        self.event(1, 6, "submit", answer="24")
        self.event(1, 7, "submit", answer="168.00", token="final")
        self.event(1, 7, "submit", answer="168.00", token="final")
        self.event(2, 0, "skip")
        self.event(0, 0, "submit", answer=self.draft["items"][0]["answer"])
        notebook.initialize(self.path)
        items = self.api("review")["sheet"]["items"]
        self.assertEqual([q["status"] for q in items], ["独立答对", "提示后答对", "已跳过", "未开始"])
        self.assertTrue(items[1]["corrected"])
        self.assertEqual(items[1]["answers"], ["24", "168.00"])
        self.assertEqual(len(items[1]["events"]), 8)
        self.assertEqual(items[1]["events"][3]["note"], "96 ÷ 4")
        self.assertIsNone(items[2]["correct"])
        new = self.api("generate", source="本地", config=DEFAULT, id=self.sid)
        draft = self.api("admin", **new)["sheet"]
        self.assertEqual(draft["items"][0]["skill"], "归一问题")
        self.assertNotIn("贴纸", draft["items"][0]["prompt"])
        self.assertEqual(self.api("study")["sheet"]["id"], self.sid)

    def test_open_review_and_correction(self):
        self.draft["items"][0].update(kind="open", answer="", prompt="为什么要先求一份的量？")
        self.publish()
        self.assertEqual(self.event(0, 0, "submit", answer="每份相同")["status"], "待复核")
        self.assertEqual(self.event(0, 1, "mark", correct=True, reason="口述解释完整")["status"], "复核通过")
        self.event(1, 0, "submit", answer="NaN", expected=400)
        self.event(1, 0, "submit", answer="167")
        self.assertEqual(self.event(1, 1, "submit", answer="168")["status"], "订正答对")
        self.assertEqual(self.api("review")["sheet"]["items"][0]["answers"], ["每份相同"])

    def test_local_templates_and_hint_validation(self):
        for level in ("基础", "适中", "挑战"):
            items = local_sheet(dict(DEFAULT, level=level, topic="加减乘除", count=4))
            self.assertEqual([q["skill"] for q in items], ["加法", "减法", "乘法", "除法"])
            a, _, b, *_ = items[-1]["prompt"].split()
            self.assertEqual(int(a), int(b)*int(items[-1]["answer"]))
        self.draft["items"][1]["hints"][0] = "答案是168。"
        self.api("save", expected=400, **self.draft, publish=True)
        self.assertIsNone(self.api("study")["sheet"])

    def test_codex_process_contract(self):
        # Stand-in executable verifies stdin, schema, flags and the output file.
        self.publish()
        self.event(1, 0, "draft", note="PRIVATE_NOTE", answer="")
        self.event(1, 1, "submit", answer="24")
        binary = self.path.parent / "cli"
        binary.write_text("""#!/usr/bin/env python3
import sys, json
args = sys.argv
def value(name): return args[args.index(name)+1]
assert args[1] == 'exec' and args[-1] == '-'
assert value('--sandbox') == 'read-only' and '--ephemeral' in args
prompt = sys.stdin.read()
assert 'PRIVATE_NOTE' not in prompt and '24' in prompt
schema = json.load(open(value('--output-schema')))
if 'hint' in schema['properties']:
    assert open(value('--image'), 'rb').read().startswith(bytes([137,80,78,71]))
    result = {'hint':'你求出的量表示什么？'}
elif 'items' in schema['properties']:
    result = {'items': [""" + repr(self.draft["items"][1]) + """]}
else:
    result = {'observations':'首答为24', 'hypothesis':'待验证', 'next':'换情境'}
json.dump(result, open(value('-o'),'w'))
""", encoding="utf-8")
        binary.chmod(0o700)
        with patch.dict(os.environ, CODEX_BIN=str(binary)):
            png = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
                   "AAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
            self.api("ask", id=self.sid, pos=1, image=png)
            self.api("analyze", id=self.sid)
            self.assertEqual(self.api("review")["sheet"]["report"]["next"], "换情境")
            self.api("generate", id=self.sid, config=dict(DEFAULT, count=1), source="Codex")
        self.event(1, 2, "submit", answer="168")
        self.assertIsNone(self.api("review")["sheet"]["report"])
        with patch.dict(os.environ, CODEX_BIN=str(binary) + "-missing"):
            self.api("generate", expected=400, config=DEFAULT, source="Codex")
        self.assertEqual(len(self.api("admin")["drafts"]), 1)

    def test_live_help_uses_current_work_and_previous_turns(self):
        self.publish()
        self.event(1, 0, "submit", answer="24")
        with patch("coach.codex.invoke") as model:
            for i in range(4):
                reply = f"测试提示 {i+1}"
                model.return_value = {"hint": reply}
                question = f"测试提问 {i+1}"
                result = self.api("ask", id=self.sid, pos=1, question=question,
                                  note="96 ÷ 4 = 24", answer="24", image="sample-image")
                args, kwargs = model.call_args
                self.assertEqual(args[1]["work"], "96 ÷ 4 = 24")
                self.assertEqual(args[1]["submissions"], ["24"])
                self.assertEqual(len(args[1]["previous_hints"]), i)
                self.assertEqual(kwargs["image"], "sample-image")
                self.event(1, i+1, "coach", question=question, text=result["text"])
            model.return_value = {"hint": "结果应该是168枚。"}
            self.api("ask", expected=400, id=self.sid, pos=1)
        # Requests that never reached the learner do not change their score.
        state = self.event(1, 5, "hint")
        self.assertEqual(len(state["hints"]), 5)
        self.assertEqual(self.event(1, 6, "submit", answer="168")["status"], "提示后答对")

    def test_offline_mode_and_word_problems(self):
        result = self.api("generate", source="应用题", config=dict(DEFAULT, live=False))
        draft = self.api("admin", **result)["sheet"]
        self.assertEqual([q["skill"] for q in draft["items"]], ["倍数关系", "乘法分配律", "合作效率", "往返行程"])
        self.api("save", **draft, publish=True)
        with patch("coach.codex.invoke") as model:
            self.api("ask", id=draft["id"], pos=0, expected=400)
            model.assert_not_called()
        follow = self.api("generate", source="本地", config=draft["config"], id=draft["id"])
        items = self.api("admin", **follow)["sheet"]["items"]
        self.assertIn("故事书", items[0]["prompt"])
