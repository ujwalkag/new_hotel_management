"""Loopback-only HTTP server for the standalone emergency database manager."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import time
import webbrowser
from dataclasses import dataclass
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from manager import DEFAULT_DATABASE_PATH, ManagerError, DatabaseManager


APP_DIR = Path(__file__).resolve().parent
STATIC_FILES = {
    "/static/app.css": ("text/css; charset=utf-8", APP_DIR / "static" / "app.css"),
    "/static/app.js": (
        "application/javascript; charset=utf-8",
        APP_DIR / "static" / "app.js",
    ),
}
SESSION_SECONDS = 30 * 60


@dataclass
class Session:
    csrf_token: str
    expires_at: float


class Runtime:
    def __init__(self, manager: DatabaseManager, open_browser: bool):
        self.manager = manager
        self.open_browser = open_browser
        self.sessions: dict[str, Session] = {}
        self.login_attempts: dict[str, list[float]] = {}

    def new_session(self) -> tuple[str, Session]:
        token = secrets.token_urlsafe(32)
        session = Session(secrets.token_urlsafe(32), time.time() + SESSION_SECONDS)
        self.sessions[token] = session
        return token, session

    def find_session(self, cookie_header: str | None) -> tuple[str, Session] | None:
        if not cookie_header:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(cookie_header)
        except Exception:
            return None
        morsel = cookie.get("dbm_session")
        if not morsel:
            return None
        token = morsel.value
        session = self.sessions.get(token)
        if not session or session.expires_at < time.time():
            self.sessions.pop(token, None)
            return None
        session.expires_at = time.time() + SESSION_SECONDS
        return token, session

    def allow_login(self, client: str) -> bool:
        now = time.time()
        attempts = [attempt for attempt in self.login_attempts.get(client, []) if attempt > now - 60]
        self.login_attempts[client] = attempts
        return len(attempts) < 5

    def record_failed_login(self, client: str) -> None:
        self.login_attempts.setdefault(client, []).append(time.time())


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "HotelEmergencyDBManager/1.0"

    @property
    def runtime(self) -> Runtime:
        return self.server.runtime  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[{self.log_date_time_string()}] {self.address_string()} {fmt % args}")

    def _send(
        self,
        status: HTTPStatus,
        content: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; base-uri 'none'")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)

    def _json(
        self,
        status: HTTPStatus,
        payload: dict[str, Any],
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self._send(
            status,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
            extra_headers,
        )

    def _body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ManagerError("Invalid request length.") from exc
        if not 0 < length <= 1_000_000:
            raise ManagerError("Request body is empty or too large.")
        try:
            body = json.loads(self.rfile.read(length))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ManagerError("Request body must contain valid JSON.") from exc
        if not isinstance(body, dict):
            raise ManagerError("Request JSON must be an object.")
        return body

    def _session(self) -> tuple[str, Session] | None:
        return self.runtime.find_session(self.headers.get("Cookie"))

    def _csrf_session(self) -> tuple[str, Session]:
        found = self._session()
        if not found:
            raise PermissionError("Sign in again.")
        token, session = found
        if not secrets.compare_digest(
            self.headers.get("X-DBM-CSRF", ""), session.csrf_token
        ):
            raise PermissionError("Security token is invalid. Reload the manager.")
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).hostname != "127.0.0.1":
            raise PermissionError("Cross-origin requests are not allowed.")
        return token, session

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/":
                self._send(
                    HTTPStatus.OK,
                    (APP_DIR / "templates" / "index.html").read_bytes(),
                    "text/html; charset=utf-8",
                )
                return
            static = STATIC_FILES.get(parsed.path)
            if static:
                self._send(HTTPStatus.OK, static[1].read_bytes(), static[0])
                return
            if parsed.path == "/api/session":
                found = self._session()
                self._json(
                    HTTPStatus.OK,
                    {
                        "authenticated": bool(found),
                        "csrf_token": found[1].csrf_token if found else "",
                        "database": str(self.runtime.manager.database_path),
                    },
                )
                return
            if not self._session():
                self._json(HTTPStatus.UNAUTHORIZED, {"error": "Sign in again."})
                return
            query = parse_qs(parsed.query)
            if parsed.path == "/api/schema":
                tables = self.runtime.manager.tables()
                self._json(
                    HTTPStatus.OK,
                    {
                        "database": str(self.runtime.manager.database_path),
                        "tables": [
                            {
                                "name": table.name,
                                "label": table.label,
                                "group": table.group,
                                "columns": table.columns,
                                "primary_key": table.primary_key,
                                "row_count": table.row_count,
                                "hidden_count": table.hidden_count,
                                "can_soft_delete": table.can_soft_delete,
                                "can_purge_all": table.can_purge_all,
                                "foreign_keys": self.runtime.manager.table_schema(
                                    table.name
                                )["foreign_keys"],
                                "indexes": self.runtime.manager.table_schema(
                                    table.name
                                )["indexes"],
                                "create_sql": self.runtime.manager.table_schema(
                                    table.name
                                )["create_sql"],
                            }
                            for table in tables
                        ],
                        "audit": self.runtime.manager.audit.recent(),
                    },
                )
                return
            if parsed.path == "/api/records":
                table = query.get("table", [""])[0]
                result = self.runtime.manager.records(
                    table,
                    query.get("q", [""])[0],
                    query.get("state", ["all"])[0],
                    int(query.get("page", ["1"])[0]),
                    int(query.get("page_size", ["40"])[0]),
                )
                self._json(HTTPStatus.OK, result)
                return
            if parsed.path == "/api/record":
                self._json(
                    HTTPStatus.OK,
                    {
                        "record": self.runtime.manager.record(
                            query.get("table", [""])[0],
                            query.get("id", [""])[0],
                        )
                    },
                )
                return
            self._json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
        except (ManagerError, ValueError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception:
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Unexpected manager error. Check the console."})
            raise

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/login":
                client = self.client_address[0]
                if not self.runtime.allow_login(client):
                    self._json(
                        HTTPStatus.TOO_MANY_REQUESTS,
                        {"error": "Too many failed attempts. Try again in one minute."},
                    )
                    return
                body = self._body()
                pin = str(body.get("pin", ""))
                if not self.runtime.manager.verify_admin_pin(pin):
                    self.runtime.record_failed_login(client)
                    self._json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid Admin PIN."})
                    return
                token, session = self.runtime.new_session()
                self.runtime.login_attempts.pop(client, None)
                self._json(
                    HTTPStatus.OK,
                    {"authenticated": True, "csrf_token": session.csrf_token},
                    {
                        "Set-Cookie": (
                            f"dbm_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS}"
                        )
                    },
                )
                return

            self._csrf_session()
            body = self._body()
            if parsed.path == "/api/logout":
                found = self.runtime.find_session(self.headers.get("Cookie"))
                if found:
                    self.runtime.sessions.pop(found[0], None)
                self._json(
                    HTTPStatus.OK,
                    {"authenticated": False},
                    {"Set-Cookie": "dbm_session=; Path=/; Max-Age=0; SameSite=Strict"},
                )
                return
            if parsed.path == "/api/save":
                self._json(
                    HTTPStatus.OK,
                    self.runtime.manager.save_record(
                        str(body.get("table", "")),
                        body.get("id"),
                        body.get("values", {}),
                    ),
                )
                return
            if parsed.path == "/api/impact":
                ids = body.get("ids", [])
                self._json(
                    HTTPStatus.OK,
                    {
                        "impact": self.runtime.manager.delete_impact(
                            str(body.get("table", "")), ids
                        )
                    },
                )
                return
            if parsed.path == "/api/action":
                self._json(
                    HTTPStatus.OK,
                    self.runtime.manager.perform_action(
                        str(body.get("table", "")),
                        str(body.get("action", "")),
                        body.get("ids", []),
                        str(body.get("pin", "")),
                        str(body.get("confirmation", "")),
                    ),
                )
                return
            self._json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
        except PermissionError as exc:
            self._json(HTTPStatus.UNAUTHORIZED, {"error": str(exc)})
        except (ManagerError, ValueError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception:
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Unexpected manager error. Check the console."})
            raise


class EmergencyServer(HTTPServer):
    def __init__(self, address: tuple[str, int], runtime: Runtime):
        super().__init__(address, RequestHandler)
        self.runtime = runtime


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Standalone loopback-only emergency manager for hotel db.sqlite3."
    )
    parser.add_argument(
        "--database",
        default=os.environ.get("HOTEL_DATABASE_PATH", str(DEFAULT_DATABASE_PATH)),
        help="Path to the hotel SQLite database.",
    )
    parser.add_argument("--port", type=int, default=8157)
    parser.add_argument("--no-browser", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    manager = DatabaseManager(args.database)
    try:
        manager.validate_database()
        server = EmergencyServer(("127.0.0.1", args.port), Runtime(manager, not args.no_browser))
    except (ManagerError, OSError) as exc:
        print(f"Cannot start emergency database manager: {exc}")
        return 2
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Emergency database manager: {url}")
    print(f"Database: {manager.database_path}")
    print("This server is available only on 127.0.0.1. Press Ctrl+C to stop.")
    if server.runtime.open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping emergency database manager.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
