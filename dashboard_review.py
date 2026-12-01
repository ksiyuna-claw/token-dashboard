"""Authenticated review routes, mounted under /review/ by the dashboard."""
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

DATA = Path.home() / "Library/Application Support/KuangReviewDesk"


def configured_videos():
    try:
        return json.loads((DATA / "videos.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def notes_database():
    db = sqlite3.connect(DATA / "notes.sqlite")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, video TEXT, seconds REAL, text TEXT)")
    return db


class ReviewRoutes:
    def review_reply(self, status, content_type, length, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()

    def review_json(self, data, status=200, headers=()):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.review_reply(status, "application/json; charset=utf-8", len(body), headers)
        if self.command != "HEAD":
            self.wfile.write(body)

    def review_get(self, path):
        videos = configured_videos()
        if path == "/review/videos":
            self.review_json([{key: value for key, value in video.items() if key != "file"} for video in videos.values()])
            return
        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "review" and parts[1] in {"media", "notes"} and parts[2] in videos:
            if parts[1] == "media":
                self.send_video(videos[parts[2]]["file"])
            else:
                with notes_database() as db:
                    rows = db.execute("SELECT id, seconds, text FROM notes WHERE video = ? ORDER BY seconds, id", (parts[2],))
                    self.review_json([dict(row) for row in rows])
            return
        self.review_json({"error": "没有这个审片项目"}, 404)

    def send_video(self, filename):
        # Catalog entries use single filenames in this private runtime directory.
        file = DATA / Path(filename).name
        try:
            source = file.open("rb")
        except FileNotFoundError:
            self.review_json({"error": "预览文件还没准备好"}, 404)
            return
        with source:
            size = file.stat().st_size
            first, last = 0, size - 1
            headers = [("Accept-Ranges", "bytes")]
            range_header = self.headers.get("Range")
            status = 200
            if range_header:
                match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", range_header)
                if not match or not any(match.groups()):
                    self.review_reply(416, "video/mp4", 0, [("Content-Range", f"bytes */{size}")])
                    return
                start, end = match.groups()
                if start:
                    first = int(start)
                    if end:
                        last = min(last, int(end))
                else:
                    first = max(0, size - int(end))
                if first > last:
                    self.review_reply(416, "video/mp4", 0, [("Content-Range", f"bytes */{size}")])
                    return
                status = 206
                headers.append(("Content-Range", f"bytes {first}-{last}/{size}"))
            count = last - first + 1
            self.review_reply(status, "video/mp4", count, headers)
            if self.command != "HEAD":
                source.seek(first)
                try:
                    while count:
                        block = source.read(min(256 * 1024, count))
                        if not block:
                            break
                        self.wfile.write(block)
                        count -= len(block)
                except (BrokenPipeError, ConnectionResetError):
                    pass

    def review_post(self, path):
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            self.review_json({"error": "请从看板提交意见"}, 403)
            return
        if self.headers.get_content_type() != "application/json" or self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.review_json({"error": "请求格式无效"}, 400)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, UnicodeError):
            self.review_json({"error": "请求格式无效"}, 400)
            return
        match = re.fullmatch(r"/review/notes/([a-z0-9-]{1,64})", path)
        videos = configured_videos()
        if not match or match[1] not in videos:
            self.review_json({"error": "没有这个审片项目"}, 404)
            return
        action = data.get("action", "create")
        if action in ("edit", "delete"):
            self.review_change_note(match[1], action, data)
            return
        if action != "create":
            self.review_json({"error": "无法识别这项操作"}, 400)
            return
        seconds, text = data.get("seconds"), data.get("text")
        if type(seconds) not in (float, int) or not 0 <= seconds <= videos[match[1]]["duration"] or not isinstance(text, str) or not 0 < len(text.strip()) <= 500:
            self.review_json({"error": "请填写 1 到 500 字的意见"}, 400)
            return
        with notes_database() as db:
            db.execute("INSERT INTO notes(video, seconds, text) VALUES (?, ?, ?)", (match[1], round(seconds, 2), text.strip()))
        self.review_json({"ok": True}, 201)

    def review_change_note(self, video, action, data):
        note_id = data.get("id")
        if type(note_id) is not int or not 0 < note_id < 2**63:
            self.review_json({"error": "意见编号无效"}, 400)
            return
        original = data.get("original")
        seconds = data.get("seconds")
        if not isinstance(original, str) or type(seconds) not in (int, float) or not 0 <= seconds < 2**63:
            self.review_json({"error": "意见版本无效"}, 400)
            return
        where = " WHERE video = ? AND id = ? AND text = ? AND seconds = ?"
        params = (video, note_id, original, seconds)
        with notes_database() as db:
            if action == "delete":
                result = db.execute("DELETE FROM notes" + where, params)
            else:
                text = data.get("text")
                if not isinstance(text, str) or not 0 < len(text.strip()) <= 500:
                    self.review_json({"error": "请填写 1 到 500 字的意见"}, 400)
                    return
                result = db.execute("UPDATE notes SET text = ?" + where, (text.strip(), *params))
        if not result.rowcount:
            self.review_json({"error": "这条意见已经变更，请刷新后再试"}, 409)
            return
        self.review_json({"ok": True})
