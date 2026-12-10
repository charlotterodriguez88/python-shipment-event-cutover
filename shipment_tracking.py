"""A focused shipment notification workflow."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol

from pydantic import BaseModel, Field


class ShipmentUpdate(BaseModel):
    shipment_id: str
    recipient: str
    status: str
    occurred_at: str
    proof_of_delivery_file: str | None = None
    exception_code: str | None = None
    exception_note: str | None = None


class ShipmentDecision(BaseModel):
    shipment_id: str
    needs_attention: bool
    customer_status: str
    proof_of_delivery_file: str | None
    message_id: str | None = None
    email_events: list[str] = Field(default_factory=list)


@dataclass
class Shipment:
    shipment_id: str
    events: list[ShipmentUpdate] = field(default_factory=list)
    message_id: str | None = None


class InfraiError(Exception):
    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class HttpTransport(Protocol):
    def __call__(self, method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> tuple[int, Mapping[str, str], bytes]: ...


def urlopen_transport(method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> tuple[int, Mapping[str, str], bytes]:
    request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


class InfraiEmailClient:
    def __init__(self, api_key: str | None = None, transport: HttpTransport = urlopen_transport) -> None:
        self.api_key = api_key or os.environ.get("INFRAI_API_KEY", "")
        self.transport = transport
        self.base_url = "https://api.infrai.cc"

    def _request(self, method: str, path: str, payload: Mapping[str, Any] | None = None, query: str = "", request_id: str | None = None) -> Mapping[str, Any]:
        if not self.api_key:
            raise ValueError("INFRAI_API_KEY is required")
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        if request_id:
            headers["Idempotency-Key"] = request_id
        for attempt in range(3):
            status, response_headers, raw = self.transport(method, f"{self.base_url}{path}{query}", headers, body)
            envelope = json.loads(raw)
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                if status == 429 and attempt < 2:
                    delay = int(response_headers.get("Retry-After", "1"))
                    time.sleep(delay * (2**attempt))
                    continue
                raise InfraiError(str(detail.get("code", "REQUEST_REJECTED")), detail, status)
            if status >= 500:
                if attempt < 2:
                    time.sleep(2**attempt)
                    continue
                raise InfraiError("REMOTE_SERVICE", envelope.get("error", {}), status)
            return envelope
        raise InfraiError("RETRY_EXHAUSTED", {}, 503)

    def send_update(self, update: ShipmentUpdate, request_id: str) -> str:
        envelope = self._request("POST", "/v1/email/send", {"to": update.recipient, "subject": f"Shipment {update.shipment_id}: {update.status}", "body": update.exception_note or f"Shipment status: {update.status} at {update.occurred_at}"}, request_id=request_id)
        data = envelope.get("data", {})
        return str(data["message_id"])

    def list_events(self, message_id: str) -> Mapping[str, Any]:
        query = urllib.parse.urlencode({"message_id": message_id})
        return self._request("GET", "/v1/email/event/list", query=f"?{query}")


class CampaignService:
    def __init__(self, client: InfraiEmailClient, sender: Callable[[ShipmentUpdate, str], str] | None = None) -> None:
        self.client = client
        self.sender = sender or client.send_update
        self._reads_after_send = sender is None

    def record_update(self, shipment: Shipment, update: ShipmentUpdate) -> ShipmentDecision:
        shipment.events.append(update)
        attention = bool(update.exception_code or update.status.lower() in {"exception", "failed"})
        message_id = self.sender(update, f"shipment:{update.shipment_id}:{update.occurred_at}")
        shipment.message_id = message_id
        email_events: list[str] = []
        list_events = getattr(self.client, "list_events", None)
        if self._reads_after_send and callable(list_events):
            event_response = list_events(message_id)
            event_data = event_response.get("data", event_response)
            raw_events = event_data.get("events", []) if isinstance(event_data, Mapping) else event_data
            for event in raw_events if isinstance(raw_events, list) else []:
                event_type = event.get("type") if isinstance(event, Mapping) else event
                if event_type in {"opened", "bounced", "delivered"}:
                    email_events.append(str(event_type))
        return ShipmentDecision(shipment_id=shipment.shipment_id, needs_attention=attention, customer_status=update.status, proof_of_delivery_file=update.proof_of_delivery_file, message_id=message_id, email_events=email_events)


def demo_update() -> ShipmentUpdate:
    return ShipmentUpdate(shipment_id="SHP-1042", recipient=os.environ.get("DEMO_EMAIL_TO", "demo@example.com"), status="exception", occurred_at="2026-10-24T09:30:00Z", proof_of_delivery_file="pod/SHP-1042.jpg", exception_code="ADDRESS_CHECK", exception_note="Carrier needs an address confirmation.")
