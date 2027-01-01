"""A small stand-in for the Cloudflare D1 HTTP API, with the limits measured on the real service.

It keeps the tests fast, free and repeatable. It proves nothing about Cloudflare itself: for that,
`python -m app.d1 check` and the test run described in docs/D1.md use the real database.
"""

import json
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ACCOUNT, DATABASE, TOKEN = "a" * 32, "00000000-0000-4000-8000-000000000000", "test-token-that-is-not-real"


class FakeD1:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        for limit, value in ((sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 100), (sqlite3.SQLITE_LIMIT_SQL_LENGTH, 100_000),
                             (sqlite3.SQLITE_LIMIT_LIKE_PATTERN_LENGTH, 50), (sqlite3.SQLITE_LIMIT_FUNCTION_ARG, 32)):
            self.db.setlimit(limit, value)
        self.lock = threading.Lock()
        self.calls = 0
        # What goes wrong with the next calls: "down" (not carried out), "lost" (carried out, but no answer), "limit"
        self.problems: list[str] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                status, answer = fake.answer(self.path, self.headers.get("Authorization"), body)
                if status is None:
                    self.close_connection = True
                    return
                content = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *_):
                pass

            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def query(self, sql, *params):
        with self.lock:
            return self.db.execute(sql, params).fetchall()

    def answer(self, path, authorization, body):
        self.calls += 1
        problem = self.problems.pop(0) if self.problems else None
        if problem == "down":
            return None, None
        if problem == "limit":
            return 429, {"success": False, "errors": [{"message": "Rate limited"}], "result": None}
        if authorization != f"Bearer {TOKEN}":
            return 401, {"success": False, "errors": [{"code": 10000, "message": "Authentication error"}], "result": None}
        if path.rpartition("/")[0] != f"/accounts/{ACCOUNT}/d1/database/{DATABASE}":
            return 404, {"success": False, "errors": [{"message": "not found"}], "result": None}
        raw, results = path.endswith("/raw"), []
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                for item in body["batch"]:
                    if item["sql"].lstrip().upper().startswith(("BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT")):
                        raise sqlite3.OperationalError("To execute a transaction, please use the state.storage.transaction() API")
                    before = self.db.total_changes
                    # JavaScript has one kind of number
                    cursor = self.db.execute(item["sql"], [float(p) if isinstance(p, int) else p for p in item.get("params", [])])
                    columns = [c[0] for c in cursor.description or []]
                    rows = [[list(v) if isinstance(v, bytes) else v for v in row] for row in cursor.fetchall()]
                    results.append({
                        "success": True, "meta": {"changes": self.db.total_changes - before},
                        "results": {"columns": columns, "rows": rows} if raw else [dict(zip(columns, row, strict=True)) for row in rows],
                    })
                self.db.execute("COMMIT")
            except (sqlite3.Error, sqlite3.Warning) as error:
                if self.db.in_transaction:
                    self.db.execute("ROLLBACK")
                message = f"{error}: {getattr(error, 'sqlite_errorname', 'SQLITE_ERROR')}"
                return 400, {"success": False, "errors": [{"code": 7500, "message": message}], "result": None}
        if problem == "lost":
            return None, None
        return 200, {"success": True, "errors": [], "messages": [], "result": results}
