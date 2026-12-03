"""Thin, tested REST client for Zammad API v1."""

from __future__ import annotations

from typing import Any

import requests


class ZammadAPIError(RuntimeError):
    """Raised when Zammad returns a non-2xx HTTP response."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"Zammad API error ({status_code}): {message}")
        self.status_code = status_code
        self.message = message


class ZammadClient:
    """Wrapper over Zammad REST API v1 using token or basic authentication."""

    def __init__(
        self,
        base_url: str,
        api_token: str = "",
        username: str = "",
        password: str = "",
        timeout: float = 15.0,
        suppress_notifications: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        if suppress_notifications:
            self.session.headers.update({"X-Zammad-Suppress-Notifications": "true"})

        if api_token:
            self.session.headers.update({"Authorization": f"Bearer {api_token}"})
        elif username and password:
            self.session.auth = (username, password)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        resp = self.session.request(
            method=method,
            url=url,
            params=params,
            json=json_body,
            timeout=self.timeout,
        )
        if not resp.ok:
            raise ZammadAPIError(resp.status_code, resp.text)
        if not resp.text.strip():
            return None
        return resp.json()

    def is_reachable(self) -> bool:
        """Return True when the Zammad web server responds on /api/v1/signshow."""
        try:
            self._request("GET", "/api/v1/signshow")
            return True
        except Exception:
            return False

    def create_access_token(self, name: str, permissions: list[str] | None = None) -> str:
        """Mint a personal access token using current credentials."""
        payload = {
            "name": name,
            "permission": permissions or ["admin", "ticket.agent"],
        }
        data = self._request("POST", "/api/v1/user_access_tokens", json_body=payload)
        return str(data["token"])

    # --- Groups ---
    def list_groups(self) -> list[dict[str, Any]]:
        return list(self._request("GET", "/api/v1/groups"))

    def ensure_group(self, name: str, note: str = "") -> dict[str, Any]:
        for group in self.list_groups():
            if group.get("name") == name:
                return group
        return self._request(
            "POST",
            "/api/v1/groups",
            json_body={
                "name": name,
                "active": True,
                "follow_up_possible": "yes",
                "note": note,
            },
        )

    # --- Users ---
    def list_users(self) -> list[dict[str, Any]]:
        return list(self._request("GET", "/api/v1/users"))

    def ensure_user(
        self,
        email: str,
        firstname: str,
        lastname: str,
        roles: list[str],
        group_names: list[str] | None = None,
    ) -> dict[str, Any]:
        matches = self._request("GET", "/api/v1/users/search", params={"query": email})
        for user in matches:
            if (user.get("email") or "").lower() == email.lower():
                return user

        payload: dict[str, Any] = {
            "firstname": firstname,
            "lastname": lastname,
            "email": email,
            "roles": roles,
            "active": True,
            "verified": True,
        }
        if group_names:
            payload["group_ids"] = {
                str(g["id"]): ["full"]
                for g in self.list_groups()
                if g.get("name") in group_names
            }
        return self._request("POST", "/api/v1/users", json_body=payload)

    def grant_current_user_groups(self, group_names: list[str]) -> dict[str, Any]:
        """Ensure the authenticated user has full access to the named groups."""
        me = self._request("GET", "/api/v1/users/me")
        group_ids = dict(me.get("group_ids") or {})
        for group in self.list_groups():
            if group.get("name") in group_names:
                group_ids[str(group["id"])] = ["full"]
        return self._request(
            "PUT",
            f"/api/v1/users/{me['id']}",
            json_body={"group_ids": group_ids},
        )

    # --- Priorities & States ---
    def list_priorities(self) -> list[dict[str, Any]]:
        return list(self._request("GET", "/api/v1/ticket_priorities"))

    def ensure_priority(self, name: str, default_create: bool = False) -> dict[str, Any]:
        for prio in self.list_priorities():
            if prio.get("name") == name:
                return prio
        return self._request(
            "POST",
            "/api/v1/ticket_priorities",
            json_body={
                "name": name,
                "default_create": default_create,
                "active": True,
            },
        )

    def list_states(self) -> list[dict[str, Any]]:
        return list(self._request("GET", "/api/v1/ticket_states"))

    # --- SLAs ---
    def list_slas(self) -> list[dict[str, Any]]:
        return list(self._request("GET", "/api/v1/slas"))

    def ensure_sla(
        self,
        name: str,
        priority_id: int,
        first_response_time: int,
        update_time: int,
        solution_time: int,
        calendar_id: int = 1,
    ) -> dict[str, Any]:
        for sla in self.list_slas():
            if sla.get("name") == name:
                return sla
        return self._request(
            "POST",
            "/api/v1/slas",
            json_body={
                "name": name,
                "calendar_id": calendar_id,
                "first_response_time": first_response_time,
                "update_time": update_time,
                "solution_time": solution_time,
                "condition": {
                    "ticket.priority_id": {
                        "operator": "is",
                        "value": str(priority_id),
                    }
                },
            },
        )

    # --- Tickets & Tags ---
    def list_tickets(self, page: int = 1, per_page: int = 100) -> list[dict[str, Any]]:
        return list(
            self._request(
                "GET",
                "/api/v1/tickets",
                params={"page": page, "per_page": per_page},
            )
        )

    def search_tickets(self, query: str) -> list[dict[str, Any]]:
        result = self._request("GET", "/api/v1/tickets/search", params={"query": query})
        if isinstance(result, list):
            return result
        return list(result.get("assets", {}).get("Ticket", {}).values())

    def create_ticket(
        self,
        title: str,
        body: str,
        group: str,
        customer: str,
        priority: str = "2 normal",
        state: str = "new",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "title": title,
            "group": group,
            "customer": customer,
            "priority": priority,
            "state": state,
            "article": {
                "subject": title,
                "body": body,
                "content_type": "text/plain",
                "type": "note",
                "internal": False,
            },
        }
        ticket = self._request("POST", "/api/v1/tickets", json_body=payload)
        if tags:
            for tag in tags:
                self.add_tag(ticket["id"], tag)
        return ticket

    def update_ticket(
        self,
        ticket_id: int,
        *,
        group: str | None = None,
        priority: str | None = None,
        state: str | None = None,
        owner_email: str | None = None,
        internal_note: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if group is not None:
            payload["group"] = group
        if priority is not None:
            payload["priority"] = priority
        if state is not None:
            payload["state"] = state
        if owner_email is not None:
            payload["owner"] = owner_email
        if internal_note is not None:
            payload["article"] = {
                "subject": "Automated Python Triage",
                "body": internal_note,
                "content_type": "text/plain",
                "type": "note",
                "internal": True,
            }

        ticket = self._request("PUT", f"/api/v1/tickets/{ticket_id}", json_body=payload)
        if tags:
            for tag in tags:
                self.add_tag(ticket_id, tag)
        return ticket

    def get_ticket_articles(self, ticket_id: int) -> list[dict[str, Any]]:
        return list(self._request("GET", f"/api/v1/ticket_articles/by_ticket/{ticket_id}"))

    def add_tag(self, ticket_id: int, tag: str) -> None:
        self._request(
            "POST",
            "/api/v1/tags/add",
            json_body={"item": tag, "object": "Ticket", "o_id": ticket_id},
        )
