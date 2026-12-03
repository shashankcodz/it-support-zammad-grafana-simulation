"""Contract tests for ZammadClient and triage_pending_tickets against a local mock HTTP server."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from src.bootstrap_zammad import bootstrap_zammad
from src.triage_worker import triage_pending_tickets
from src.zammad_client import ZammadClient


class _MockZammadState:
    def __init__(self) -> None:
        self.groups: list[dict[str, Any]] = [{"id": 1, "name": "Users"}]
        self.users: list[dict[str, Any]] = []
        self.priorities: list[dict[str, Any]] = [
            {"id": 1, "name": "1 low"},
            {"id": 2, "name": "2 normal"},
            {"id": 3, "name": "3 high"},
        ]
        self.slas: list[dict[str, Any]] = []
        self.tickets: list[dict[str, Any]] = []
        self.articles: dict[int, list[dict[str, Any]]] = {}
        self.tags: dict[int, list[str]] = {}


def _make_handler(state: _MockZammadState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            if path == "/api/v1/signshow":
                self._send(200, {"status": "ok"})
            elif path == "/api/v1/groups":
                self._send(200, state.groups)
            elif path == "/api/v1/users/me":
                self._send(200, {"id": 999, "email": "admin@support-sim.local", "group_ids": {"1": ["full"]}})
            elif path == "/api/v1/users/search":
                q = (qs.get("query") or [""])[0].lower()
                self._send(200, [u for u in state.users if u["email"].lower() == q])
            elif path == "/api/v1/ticket_priorities":
                self._send(200, state.priorities)
            elif path == "/api/v1/slas":
                self._send(200, state.slas)
            elif path == "/api/v1/tickets/search":
                self._send(200, state.tickets)
            elif path.startswith("/api/v1/ticket_articles/by_ticket/"):
                tid = int(path.rsplit("/", 1)[-1])
                self._send(200, state.articles.get(tid, []))
            else:
                self._send(404, {"error": f"Unhandled GET {path}"})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            body = self._read_json()

            if path == "/api/v1/groups":
                item = {"id": len(state.groups) + 1, "name": body["name"]}
                state.groups.append(item)
                self._send(201, item)
            elif path == "/api/v1/users":
                item = {"id": len(state.users) + 1, **body}
                state.users.append(item)
                self._send(201, item)
            elif path == "/api/v1/ticket_priorities":
                item = {"id": len(state.priorities) + 1, "name": body["name"]}
                state.priorities.append(item)
                self._send(201, item)
            elif path == "/api/v1/slas":
                item = {"id": len(state.slas) + 1, **body}
                state.slas.append(item)
                self._send(201, item)
            elif path == "/api/v1/tickets":
                tid = len(state.tickets) + 1
                group_id = next(g["id"] for g in state.groups if g["name"] == body["group"])
                item = {
                    "id": tid,
                    "title": body["title"],
                    "group_id": group_id,
                    "state": body.get("state", "new"),
                    "priority": body.get("priority", "2 normal"),
                }
                state.tickets.append(item)
                state.articles[tid] = [body["article"]]
                self._send(201, item)
            elif path == "/api/v1/tags/add":
                tid = int(body["o_id"])
                state.tags.setdefault(tid, []).append(body["item"])
                self._send(200, {"success": True})
            else:
                self._send(404, {"error": f"Unhandled POST {path}"})

        def do_PUT(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            body = self._read_json()
            if path.startswith("/api/v1/tickets/"):
                tid = int(path.rsplit("/", 1)[-1])
                ticket = next(t for t in state.tickets if t["id"] == tid)
                if "group" in body:
                    ticket["group_id"] = next(g["id"] for g in state.groups if g["name"] == body["group"])
                if "priority" in body:
                    ticket["priority"] = body["priority"]
                if "state" in body:
                    ticket["state"] = body["state"]
                if "owner" in body:
                    ticket["owner"] = body["owner"]
                if "article" in body:
                    state.articles.setdefault(tid, []).append(body["article"])
                self._send(200, ticket)
            elif path.startswith("/api/v1/users/"):
                self._send(200, {"id": int(path.rsplit("/", 1)[-1]), **body})
            else:
                self._send(404, {"error": f"Unhandled PUT {path}"})

    return Handler


def test_bootstrap_and_worker_triage_against_mock_zammad() -> None:
    state = _MockZammadState()
    server = HTTPServer(("127.0.0.1", 0), _make_handler(state))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        client = ZammadClient(base_url=f"http://127.0.0.1:{server.server_port}", api_token="test")
        assert client.is_reachable() is True

        summary = bootstrap_zammad(client)
        assert summary.groups_ready == 5
        assert summary.agents_ready == 8
        assert summary.slas_ready == 4

        created = client.create_ticket(
            title="VPN outage for entire office (VPN-500)",
            body="Cisco AnyConnect failing across all users, production down.",
            group="Intake-Queue",
            customer="alex.morgan@corp.local",
        )
        triaged = triage_pending_tickets(client)
        assert triaged == 1

        updated = state.tickets[0]
        net_group_id = next(g["id"] for g in state.groups if g["name"] == "L2-Network-Infra")
        assert updated["group_id"] == net_group_id
        assert updated["priority"] == "4 critical"
        assert "auto-triaged" in state.tags[created["id"]]
    finally:
        server.shutdown()
        server.server_close()
