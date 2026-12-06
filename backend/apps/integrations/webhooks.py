"""
Outbound Webhook Engine (Day 4 + Day 7 SSRF Hardening).

- HMAC-SHA256 payload signing and constant-time verification.
- Strict SSRF validation: blocks localhost, .internal/.local hostnames,
  IPv4/IPv6 private, loopback, link-local, unspecified, reserved, multicast,
  and IPv4-mapped IPv6 addresses.
- Re-validates destination immediately before delivery (mitigating TOCTOU)
  and disables HTTP redirects (allow_redirects=False).
- Timeout handling and retry tracking via WebhookDelivery.
"""

import hashlib
import hmac
import ipaddress
import json
import logging
import socket
from typing import Any
from urllib.parse import urlparse

import requests
from django.conf import settings
from django.utils import timezone

from .models import WebhookDelivery, WebhookEndpoint

logger = logging.getLogger(__name__)

WEBHOOK_EVENTS = (
    "SYNC_COMPLETED",
    "SYNC_FAILED",
    "CRITICAL_VALIDATION_FAILURE",
    "CRITICAL_RECONCILIATION_MISMATCH",
    "AI_INVESTIGATION_COMPLETED",
)


def compute_hmac_signature(secret: str, payload_bytes: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_hmac_signature(secret: str, payload_bytes: bytes, signature: str) -> bool:
    expected = compute_hmac_signature(secret, payload_bytes)
    return hmac.compare_digest(expected, signature or "")


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Check if an IPv4/IPv6 address (including IPv4-mapped IPv6) is unsafe for outbound webhooks."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
        if _is_forbidden_ip(ip_obj.ipv4_mapped):
            return True
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    )


def validate_webhook_url(url: str) -> str:
    """Validate webhook URL against SSRF (IPv4/IPv6 private/loopback/link-local/metadata) and scheme rules."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Webhook URL must use http or https.")
    if parsed.username or parsed.password:
        raise ValueError("Webhook URL must not contain embedded credentials.")
    if not getattr(settings, "DEBUG", True) and parsed.scheme != "https":
        raise ValueError("Webhook URL must use https in production.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    # Strip IPv6 zone identifier if present (e.g., fe80::1%eth0)
    hostname_no_zone = hostname.split("%")[0]

    if (
        not hostname_no_zone
        or hostname_no_zone
        in ("localhost", "127.0.0.1", "::1", "0.0.0.0", "metadata.google.internal")
        or hostname_no_zone.endswith(".local")
        or hostname_no_zone.endswith(".internal")
    ):
        raise ValueError("Webhook URL cannot target localhost or internal hostnames.")

    # Direct IP literal check (IPv4 and IPv6)
    try:
        ip_obj = ipaddress.ip_address(hostname_no_zone)
        if _is_forbidden_ip(ip_obj):
            raise ValueError(
                "Webhook URL cannot target private, loopback, or reserved IP addresses."
            )
        return url
    except ValueError as exc:
        if "Webhook URL cannot" in str(exc):
            raise

    # Hostname: resolve DNS if available and check all returned A/AAAA records
    try:
        for info in socket.getaddrinfo(hostname_no_zone, None):
            raw_ip = info[4][0].split("%")[0]
            resolved_ip = ipaddress.ip_address(raw_ip)
            if _is_forbidden_ip(resolved_ip):
                raise ValueError(
                    "Webhook hostname resolves to a private, loopback, or reserved IP address."
                )
    except socket.gaierror:
        pass

    return url


def deliver_webhook(delivery: WebhookDelivery, max_attempts: int = 3) -> WebhookDelivery:
    """Attempt webhook HTTP POST delivery with SSRF re-check, no redirects, timeout, and retries."""
    endpoint = delivery.endpoint
    try:
        validate_webhook_url(endpoint.url)
    except ValueError as exc:
        delivery.status = WebhookDelivery.Status.FAILED
        delivery.error_message = f"SSRF validation blocked delivery: {exc}"
        delivery.save()
        return delivery

    body_bytes = json.dumps(delivery.payload_json, separators=(",", ":"), default=str).encode(
        "utf-8"
    )
    signature = (
        compute_hmac_signature(endpoint.signing_secret, body_bytes)
        if endpoint.signing_secret
        else ""
    )
    delivery.signature_header = signature

    headers = {
        "Content-Type": "application/json",
        "X-HCM-Event": delivery.event_type,
    }
    if signature:
        headers["X-HCM-Signature"] = signature

    last_error = ""
    last_status = None

    for attempt in range(1, max_attempts + 1):
        try:
            resp = requests.post(
                endpoint.url,
                data=body_bytes,
                headers=headers,
                timeout=endpoint.timeout_seconds or 5,
                allow_redirects=False,
            )
            last_status = resp.status_code
            if 300 <= resp.status_code < 400:
                last_error = (
                    f"Redirect response (HTTP {resp.status_code}) blocked for SSRF protection."
                )
            elif 200 <= resp.status_code < 300:
                delivery.status = WebhookDelivery.Status.DELIVERED
                delivery.http_status = resp.status_code
                delivery.error_message = ""
                delivery.delivered_at = timezone.now()
                delivery.save()
                return delivery
            else:
                last_error = f"Endpoint returned HTTP {resp.status_code}."
        except requests.RequestException as exc:
            last_error = f"Delivery error: {exc.__class__.__name__}"

        delivery.retry_count = attempt

    delivery.status = WebhookDelivery.Status.FAILED
    delivery.http_status = last_status
    delivery.error_message = last_error
    delivery.save()
    return delivery


def dispatch_webhook_event(
    organization, event_type: str, summary_payload: dict[str, Any]
) -> list[WebhookDelivery]:
    """
    Create and deliver webhook notifications for all active endpoints
    subscribed to `event_type` within `organization`.
    """
    endpoints = WebhookEndpoint.objects.filter(organization=organization, is_active=True)
    deliveries: list[WebhookDelivery] = []
    envelope = {
        "event": event_type,
        "organization_id": str(organization.id),
        "timestamp": timezone.now().isoformat(),
        "data": summary_payload,
    }

    for ep in endpoints:
        subscribed = ep.events_json or []
        if subscribed and event_type not in subscribed:
            continue
        delivery = WebhookDelivery.objects.create(
            organization=organization,
            endpoint=ep,
            event_type=event_type,
            payload_json=envelope,
            status=WebhookDelivery.Status.PENDING,
        )
        deliveries.append(deliver_webhook(delivery))
    return deliveries
