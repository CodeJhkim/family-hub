from urllib.parse import quote

import httpx

from .calendar import SEOUL
from .db import database_path

SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
API = "https://www.googleapis.com/calendar/v3"
CREDENTIALS = database_path.parent / "google-calendar-credentials.json"


class GoogleAPIError(Exception):
    def __init__(self, status: int):
        self.status = status
        super().__init__(f"Google Calendar API status {status}")


class GoogleCalendarClient:
    def __init__(self, client):
        self.client = client

    def request(self, method, path, *, etag=None, **kwargs):
        headers = {"If-Match": etag} if etag else {}
        response = self.client.request(method, API + path, headers=headers, **kwargs)
        if not response.is_success:
            raise GoogleAPIError(response.status_code)
        return response.json() if response.content else None

    @staticmethod
    def events_path(calendar_id):
        return f"/calendars/{quote(calendar_id, safe='')}/events"

    def create_calendar(self):
        return self.request("POST", "/calendars", json={
            "summary": "Family Hub · Dad 테스트",
            "timeZone": SEOUL.key,
        })["id"]

    def list_events(self, calendar_id):
        path = self.events_path(calendar_id)
        params = {"showDeleted": "true", "singleEvents": "false", "maxResults": 250}
        rows = []
        while True:
            page = self.request("GET", path, params=params)
            rows.extend(page.get("items", []))
            if not page.get("nextPageToken"):
                return rows
            params["pageToken"] = page["nextPageToken"]

    def insert(self, calendar_id, remote_id, body):
        body = {
            **body,
            **{name: {key: value for key, value in body[name].items() if value is not None}
               for name in ("start", "end")},
            "id": remote_id,
            "reminders": {"useDefault": False, "overrides": []},
        }
        return self.request("POST", self.events_path(calendar_id), json=body)

    def update(self, calendar_id, remote, body):
        path = self.events_path(calendar_id) + "/" + quote(remote["id"], safe="")
        return self.request("PATCH", path, json=body, etag=remote["etag"])

    def delete(self, calendar_id, remote):
        path = self.events_path(calendar_id) + "/" + quote(remote["id"], safe="")
        self.request("DELETE", path, etag=remote["etag"])


def calendar_session(credentials):
    # Refresh through Google's library; the token is only passed as a request header.
    from google.auth.transport.requests import Request

    if not credentials.valid:
        transport = Request()

        def bounded_request(*args, **kwargs):
            kwargs["timeout"] = 10
            return transport(*args, **kwargs)

        credentials.refresh(bounded_request)
    return httpx.Client(headers={"Authorization": f"Bearer {credentials.token}"}, timeout=10)
