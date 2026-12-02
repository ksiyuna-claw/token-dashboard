"""Authenticated review routes (videos + editable documents), mounted under /review/ by the dashboard."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.parse import urlsplit

DATA = Path.home() / "Library/Application Support/KuangReviewDesk"
MAX_NOTE_BODY_BYTES = 8192
MAX_DOC_BODY_BYTES = 256 * 1024
MAX_DOC_CHARS = 100_000
MAX_DOC_NOTE_CHARS = 1000
MAX_REVISIONS_RETURNED = 30
VALID_ID_RE = re.compile(r"^[a-z0-9-]{1,64}$")


def configured_videos():
    try:
        return json.loads((DATA / "videos.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def configured_docs():
    try:
        raw = json.loads((DATA / "docs.json").read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except FileNotFoundError:
        return {}


def _atomic_write_text(path, text):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _teleprompter_path():
    return DATA / "teleprompter_script.json"


def _read_teleprompter_script():
    try:
        raw = json.loads(_teleprompter_path().read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except FileNotFoundError:
        return {}


def _write_teleprompter_script(text, title="", doc_id="", updated_at=""):
    payload = {
        "text": text,
        "title": title,
        "doc_id": doc_id,
        "updated_at": updated_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    _atomic_write_text(_teleprompter_path(), json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return payload


def extract_spoken_text(raw):
    """Strip markdown metadata/headings/blockquotes so teleprompter receives clean spoken script."""
    lines = []
    for line in (raw or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        stripped = line.strip()
        if not stripped:
            lines.append("")
            continue
        if re.match(r"^#{1,6}\s+", stripped):
            continue
        if re.match(r"^>\s*", stripped):
            continue
        if re.match(r"^-{3,}$", stripped):
            continue
        if re.match(r"^-\s+[^：:\n]{1,14}[：:]", stripped):
            continue
        cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", stripped)
        cleaned = re.sub(r"[*_`~]+", "", cleaned).strip()
        if cleaned:
            lines.append(cleaned)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def _remove_doc_from_registry(doc_id):
    docs_file = DATA / "docs.json"
    docs = configured_docs()
    if doc_id not in docs:
        return False
    docs.pop(doc_id, None)
    _atomic_write_text(docs_file, json.dumps(docs, ensure_ascii=False, indent=2) + "\n")
    return True


def _update_doc_registry_meta(doc_id, status, updated_at):
    docs_file = DATA / "docs.json"
    docs = configured_docs()
    if doc_id not in docs or not isinstance(docs[doc_id], dict):
        return
    docs[doc_id]["status"] = status
    docs[doc_id]["updated_at"] = updated_at
    _atomic_write_text(docs_file, json.dumps(docs, ensure_ascii=False, indent=2) + "\n")


@contextmanager
def notes_database():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / "notes.sqlite")
    db.row_factory = sqlite3.Row
    try:
        db.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, video TEXT, seconds REAL, text TEXT)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS doc_revisions ("
            "id INTEGER PRIMARY KEY, "
            "doc_id TEXT NOT NULL, "
            "version INTEGER NOT NULL, "
            "content TEXT NOT NULL, "
            "note TEXT NOT NULL DEFAULT '', "
            "status TEXT NOT NULL DEFAULT 'submitted', "
            "created_at TEXT NOT NULL)"
        )
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _read_source_text(doc):
    source_path = doc.get("source_path")
    if isinstance(source_path, str) and source_path.strip():
        candidate = Path(source_path)
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    fallback = doc.get("content")
    if isinstance(fallback, str):
        return fallback
    return None


def _public_doc_summary(doc_id, doc, latest_row=None, revision_count=0):
    status = latest_row["status"] if latest_row else doc.get("status", "pending")
    updated_at = latest_row["created_at"] if latest_row else doc.get("updated_at", "")
    return {
        "id": doc_id,
        "kind": doc.get("kind", "文稿"),
        "title": doc.get("title", doc_id),
        "stage": doc.get("stage", ""),
        "status": status,
        "summary": doc.get("summary", ""),
        "updated_at": updated_at,
        "version": latest_row["version"] if latest_row else 0,
        "revision_count": revision_count,
    }


def _load_doc_detail(doc_id, doc):
    source_text = _read_source_text(doc)
    with notes_database() as db:
        rows = db.execute(
            "SELECT id, version, content, note, status, created_at "
            "FROM doc_revisions WHERE doc_id = ? ORDER BY version DESC, id DESC",
            (doc_id,),
        ).fetchall()
    baseline_row = next((r for r in rows if r["version"] == 0), None)
    submitted_rows = [r for r in rows if r["version"] > 0]
    original_content = baseline_row["content"] if baseline_row is not None else source_text
    if original_content is None and submitted_rows:
        original_content = submitted_rows[-1]["content"]
    if original_content is None:
        return None
    latest_row = submitted_rows[0] if submitted_rows else None
    current_content = latest_row["content"] if latest_row else original_content
    meta = _public_doc_summary(doc_id, doc, latest_row=latest_row, revision_count=len(submitted_rows))
    revisions = [
        {
            "id": r["id"],
            "version": r["version"],
            "note": r["note"],
            "status": r["status"],
            "created_at": r["created_at"],
            "content": r["content"],
            "chars": len(r["content"]),
        }
        for r in submitted_rows[:MAX_REVISIONS_RETURNED]
    ]
    return {
        **meta,
        "content": current_content,
        "original_content": original_content,
        "revisions": revisions,
    }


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
        if path == "/review/teleprompter":
            self.review_json(_read_teleprompter_script())
            return
        if path == "/review/docs":
            self.review_list_docs()
            return
        doc_match = re.fullmatch(r"/review/docs/([a-z0-9-]{1,64})", path)
        if doc_match:
            self.review_get_doc(doc_match[1])
            return
        videos = configured_videos()
        if path == "/review/videos":
            # Newest versions are appended to videos.json; return newest-first directly from the API.
            ordered = list(reversed(list(videos.values())))
            self.review_json([{key: value for key, value in video.items() if key != "file"} for video in ordered])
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
        self.review_json({"error": "没有这个审核项目"}, 404)

    def review_list_docs(self):
        docs = configured_docs()
        if not docs:
            self.review_json([])
            return
        with notes_database() as db:
            rows = db.execute(
                "SELECT doc_id, version, status, created_at FROM doc_revisions "
                "WHERE version > 0 ORDER BY version DESC, id DESC"
            ).fetchall()
        latest_by_id = {}
        counts = {}
        for row in rows:
            did = row["doc_id"]
            counts[did] = counts.get(did, 0) + 1
            if did not in latest_by_id:
                latest_by_id[did] = row
        items = []
        for doc_id, doc in docs.items():
            if not isinstance(doc, dict) or not VALID_ID_RE.fullmatch(doc_id):
                continue
            items.append(_public_doc_summary(doc_id, doc, latest_row=latest_by_id.get(doc_id), revision_count=counts.get(doc_id, 0)))
        self.review_json(items)

    def review_get_doc(self, doc_id):
        docs = configured_docs()
        doc = docs.get(doc_id)
        if not isinstance(doc, dict):
            self.review_json({"error": "没有这份审核文稿"}, 404)
            return
        detail = _load_doc_detail(doc_id, doc)
        if detail is None:
            self.review_json({"error": "文稿源文件暂时读不到"}, 404)
            return
        self.review_json(detail)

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

    def _read_review_json_body(self, max_bytes):
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            self.review_json({"error": "请从看板提交审核内容"}, 403)
            return None
        if self.headers.get_content_type() != "application/json" or self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.review_json({"error": "请求格式无效"}, 400)
            return None
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= max_bytes:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
            return data
        except (ValueError, UnicodeError):
            self.review_json({"error": "请求格式无效"}, 400)
            return None

    def review_post(self, path):
        if path == "/review/teleprompter":
            data = self._read_review_json_body(MAX_DOC_BODY_BYTES)
            if data is not None:
                self.review_push_teleprompter(data)
            return
        doc_match = re.fullmatch(r"/review/docs/([a-z0-9-]{1,64})", path)
        if doc_match:
            data = self._read_review_json_body(MAX_DOC_BODY_BYTES)
            if data is not None:
                self.review_save_doc(doc_match[1], data)
            return
        data = self._read_review_json_body(MAX_NOTE_BODY_BYTES)
        if data is None:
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

    def review_save_doc(self, doc_id, data):
        docs = configured_docs()
        doc = docs.get(doc_id)
        if not isinstance(doc, dict):
            self.review_json({"error": "没有这份审核文稿"}, 404)
            return
        action = data.get("action", "submit")
        if action not in ("submit", "approve"):
            self.review_json({"error": "无法识别这项操作"}, 400)
            return
        content = data.get("content")
        note = data.get("note", "")
        if not isinstance(content, str) or not 0 < len(content.strip()) <= MAX_DOC_CHARS:
            self.review_json({"error": "正文不能为空且不能超过 10 万字"}, 400)
            return
        if not isinstance(note, str) or len(note.strip()) > MAX_DOC_NOTE_CHARS:
            self.review_json({"error": "修改备注不能超过 1000 字"}, 400)
            return
        base_version = data.get("base_version")
        if base_version is not None and (type(base_version) is not int or base_version < 0):
            self.review_json({"error": "版本号无效"}, 400)
            return

        normalized_content = content.replace("\r\n", "\n").replace("\r", "\n")
        clean_note = note.strip()
        next_status = "approved" if action == "approve" else "submitted"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        baseline_text = _read_source_text(doc)

        with notes_database() as db:
            row = db.execute(
                "SELECT COALESCE(MAX(version), 0) AS max_ver, "
                "SUM(CASE WHEN version = 0 THEN 1 ELSE 0 END) AS has_base "
                "FROM doc_revisions WHERE doc_id = ?",
                (doc_id,),
            ).fetchone()
            current_ver = int(row["max_ver"] or 0)
            has_base = int(row["has_base"] or 0) > 0
            if base_version is not None and base_version != current_ver:
                self.review_json({"error": "这份文稿已在别处更新，请刷新后再提交"}, 409)
                return
            if not has_base and baseline_text is not None:
                db.execute(
                    "INSERT INTO doc_revisions(doc_id, version, content, note, status, created_at) "
                    "VALUES (?, 0, ?, '送审原稿', 'baseline', ?)",
                    (doc_id, baseline_text, doc.get("updated_at") or now_str),
                )
            next_ver = current_ver + 1
            db.execute(
                "INSERT INTO doc_revisions(doc_id, version, content, note, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (doc_id, next_ver, normalized_content, clean_note, next_status, now_str),
            )

        # Persist runtime copy and sync back to configured output_path if present.
        _atomic_write_text(DATA / "docs" / f"{doc_id}.md", normalized_content)
        output_path = doc.get("output_path")
        synced = False
        if isinstance(output_path, str) and output_path.strip():
            out_file = Path(output_path)
            if out_file.is_absolute():
                _atomic_write_text(out_file, normalized_content)
                synced = True
        prompter_pushed = None
        archived = False
        if action == "approve":
            if doc.get("kind", "台本") == "台本":
                spoken = extract_spoken_text(normalized_content) or normalized_content.strip()
                prompter_pushed = _write_teleprompter_script(
                    spoken, title=doc.get("title", doc_id), doc_id=doc_id, updated_at=now_str
                )
            detail = _load_doc_detail(doc_id, {**doc, "status": next_status, "updated_at": now_str})
            archived = _remove_doc_from_registry(doc_id)
        else:
            _update_doc_registry_meta(doc_id, next_status, now_str)
            detail = _load_doc_detail(doc_id, configured_docs().get(doc_id, doc))

        self.review_json({"ok": True, "synced": synced, "archived": archived, "prompter": prompter_pushed, "doc": detail}, 200)

    def review_push_teleprompter(self, data):
        raw = data.get("text")
        if not isinstance(raw, str) or not 0 < len(raw.strip()) <= MAX_DOC_CHARS:
            self.review_json({"error": "提词器正文不能为空且不能超过 10 万字"}, 400)
            return
        title = data.get("title", "")
        doc_id = data.get("doc_id", "")
        if not isinstance(title, str):
            title = ""
        if not isinstance(doc_id, str):
            doc_id = ""
        clean = extract_spoken_text(raw) or raw.strip()
        payload = _write_teleprompter_script(clean, title=title[:200], doc_id=doc_id[:64])
        self.review_json({"ok": True, "prompter": payload}, 200)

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
