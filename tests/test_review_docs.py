"""Tests for unified review hub (editable documents + video review compatibility)."""
from http.server import BaseHTTPRequestHandler
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import dashboard_review


class _DummyHandler(dashboard_review.ReviewRoutes, BaseHTTPRequestHandler):
    def __init__(self, method, path, headers=None, body=b""):
        self.command = method
        self.path = path
        self.request_version = "HTTP/1.1"
        self.headers = self.MessageClass()
        for k, v in (headers or {}).items():
            self.headers[k] = v
        if body and "Content-Length" not in self.headers:
            self.headers["Content-Length"] = str(len(body))
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.status_code = None
        self.resp_headers = []

    def send_response(self, code, message=None):
        self.status_code = code

    def send_header(self, keyword, value):
        self.resp_headers.append((keyword, value))

    def end_headers(self):
        pass

    def response_json(self):
        return json.loads(self.wfile.getvalue().decode("utf-8"))


class TestReviewDocs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data_dir = self.root / "review_data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.project_dir = self.root / "project"
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self.source_file = self.project_dir / "EP002_v0.2.md"
        self.output_file = self.project_dir / "EP002_本人改稿.md"
        self.source_file.write_text("# 标题\n\n第一行原始台词。\n第二行原始台词。\n", encoding="utf-8")

        self.docs_registry = {
            "ep002-38-script": {
                "id": "ep002-38-script",
                "kind": "台本",
                "title": "EP002｜《真人秀中也需要表演吗？》",
                "stage": "v0.2 合规初稿",
                "status": "pending",
                "summary": "已按抖音规则替词",
                "source_path": str(self.source_file),
                "output_path": str(self.output_file),
                "updated_at": "2026-12-02 09:00:00",
            }
        }
        (self.data_dir / "docs.json").write_text(
            json.dumps(self.docs_registry, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        self.patcher = patch.object(dashboard_review, "DATA", self.data_dir)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.tmp.cleanup()

    def _get(self, path):
        handler = _DummyHandler("GET", path)
        handler.review_get(path)
        return handler.status_code, handler.response_json()

    def _post(self, path, payload, extra_headers=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Host": "127.0.0.1:18888",
            "Origin": "http://127.0.0.1:18888",
            "Content-Type": "application/json",
            "Sec-Fetch-Site": "same-origin",
        }
        if extra_headers:
            headers.update(extra_headers)
        handler = _DummyHandler("POST", path, headers=headers, body=body)
        handler.review_post(path)
        return handler.status_code, handler.response_json()

    def test_list_and_get_doc_hide_local_paths(self):
        status, items = self._get("/review/docs")
        self.assertEqual(status, 200)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["id"], "ep002-38-script")
        self.assertEqual(item["status"], "pending")
        self.assertNotIn("source_path", item)
        self.assertNotIn("output_path", item)

        status, detail = self._get("/review/docs/ep002-38-script")
        self.assertEqual(status, 200)
        self.assertEqual(detail["version"], 0)
        self.assertIn("第一行原始台词。", detail["content"])
        self.assertEqual(detail["content"], detail["original_content"])
        self.assertEqual(detail["revisions"], [])

    def test_submit_and_approve_sync_output_and_keep_history(self):
        status, res = self._post(
            "/review/docs/ep002-38-script",
            {
                "action": "submit",
                "content": "# 标题\n\n第一行改过的台词。\n第二行原始台词。\n",
                "note": "改顺口了一点",
                "base_version": 0,
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(res["ok"])
        self.assertTrue(res["synced"])
        self.assertEqual(res["doc"]["version"], 1)
        self.assertEqual(res["doc"]["status"], "submitted")
        self.assertEqual(len(res["doc"]["revisions"]), 1)
        self.assertEqual(res["doc"]["revisions"][0]["note"], "改顺口了一点")

        # Original source remains intact; output_path receives the edited text.
        self.assertIn("第一行原始台词。", self.source_file.read_text(encoding="utf-8"))
        self.assertIn("第一行改过的台词。", self.output_file.read_text(encoding="utf-8"))
        self.assertIn("第一行改过的台词。", (self.data_dir / "docs" / "ep002-38-script.md").read_text(encoding="utf-8"))

        # Stale base_version is rejected with 409.
        conflict_status, conflict_body = self._post(
            "/review/docs/ep002-38-script",
            {
                "action": "submit",
                "content": "冲突提交",
                "base_version": 0,
            },
        )
        self.assertEqual(conflict_status, 409)
        self.assertIn("error", conflict_body)

        # Approve transitions status to approved and bumps version to 2.
        status, res2 = self._post(
            "/review/docs/ep002-38-script",
            {
                "action": "approve",
                "content": "# 标题\n\n定稿台词。\n",
                "note": "这版直接拍",
                "base_version": 1,
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(res2["archived"])
        self.assertEqual(res2["doc"]["version"], 2)
        self.assertEqual(res2["doc"]["status"], "approved")
        self.assertEqual(len(res2["doc"]["revisions"]), 2)
        self.assertEqual(self.output_file.read_text(encoding="utf-8"), "# 标题\n\n定稿台词。\n")
        # Baseline original_content is preserved for diff view.
        self.assertIn("第一行原始台词。", res2["doc"]["original_content"])
        # Approving a script doc auto-pushes cleaned spoken text to teleprompter.
        self.assertIsNotNone(res2["prompter"])
        self.assertEqual(res2["prompter"]["text"], "定稿台词。")
        tp_status, tp_data = self._get("/review/teleprompter")
        self.assertEqual(tp_status, 200)
        self.assertEqual(tp_data["text"], "定稿台词。")
        self.assertEqual(tp_data["doc_id"], "ep002-38-script")

        # Approved doc exits the active review queue automatically (empty state).
        _, items = self._get("/review/docs")
        self.assertEqual(items, [])

    def test_manual_push_to_teleprompter_strips_markdown_notes(self):
        raw = (
            "# EP002 标题\n\n"
            "- 关联选题：#38\n"
            "---\n"
            "### ① 开场\n"
            "> 推进逻辑：先抛结论\n\n"
            "**第一句口播台词。**\n\n"
            "第二句口播台词。\n"
        )
        status, res = self._post(
            "/review/teleprompter",
            {"text": raw, "title": "EP002", "doc_id": "ep002-38-script"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(res["prompter"]["text"], "第一句口播台词。\n\n第二句口播台词。")

        status, fetched = self._get("/review/teleprompter")
        self.assertEqual(status, 200)
        self.assertEqual(fetched["text"], "第一句口播台词。\n\n第二句口播台词。")

    def test_security_and_validation_guards(self):
        status, _ = self._post(
            "/review/docs/ep002-38-script",
            {"action": "submit", "content": "x"},
            extra_headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(status, 403)

        status, _ = self._post(
            "/review/docs/ep002-38-script",
            {"action": "submit", "content": "   "},
        )
        self.assertEqual(status, 400)

        status, _ = self._post(
            "/review/docs/non-existent",
            {"action": "submit", "content": "hello"},
        )
        self.assertEqual(status, 404)

    def test_video_review_still_compatible(self):
        (self.data_dir / "videos.json").write_text(
            json.dumps({
                "v1": {"id": "v1", "title": "测试片 V1", "stage": "V1", "duration": 60, "file": "v1.mp4"},
                "v2": {"id": "v2", "title": "测试片 V2", "stage": "V2", "duration": 62, "file": "v2.mp4"},
            }),
            encoding="utf-8",
        )
        status, videos = self._get("/review/videos")
        self.assertEqual(status, 200)
        self.assertEqual([v["id"] for v in videos], ["v2", "v1"])
        self.assertNotIn("file", videos[0])

        status, res = self._post("/review/notes/v1", {"seconds": 12.5, "text": "这里换字"})
        self.assertEqual(status, 201)
        self.assertTrue(res["ok"])

        status, notes = self._get("/review/notes/v1")
        self.assertEqual(status, 200)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["text"], "这里换字")


if __name__ == "__main__":
    unittest.main()
