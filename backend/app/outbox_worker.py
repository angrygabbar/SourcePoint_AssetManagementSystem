"""SMTP outbox dispatcher. Delivery is at-least-once; SMTP has no transaction with PostgreSQL."""

from __future__ import annotations

import html
import json
import logging
import smtplib
import ssl
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import Asset, AssetEvent, OutboxEvent

logging.basicConfig(level=getattr(logging, get_settings().log_level.upper(), logging.INFO))
logger = logging.getLogger("asset_outbox")
settings = get_settings()


def send_brevo_email(recipient: str, subject: str, text_body: str, html_body: str) -> None:
    api_key = settings.brevo_api_key.get_secret_value()
    if not api_key:
        raise RuntimeError("Configure SMTP_HOST or BREVO_API_KEY to send asset notifications.")
    if not settings.smtp_from_email:
        raise RuntimeError("SMTP_FROM_EMAIL must be set to a verified Brevo sender.")
    payload = {
        "sender": {"email": settings.smtp_from_email, "name": settings.smtp_from_name},
        "to": [{"email": recipient}],
        "subject": subject,
        "textContent": text_body,
        "htmlContent": html_body,
        "tags": ["sourcepoint-asset-management"],
    }
    request = Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            if response.status != 201:
                raise RuntimeError(f"Brevo returned an unexpected status {response.status}.")
    except HTTPError as exc:
        detail = exc.read(1000).decode("utf-8", errors="replace")
        raise RuntimeError(f"Brevo rejected the asset notification ({exc.code}): {detail}") from exc


def send_email(recipient: str, subject: str, text_body: str, html_body: str, message_id: str) -> None:
    if not settings.smtp_from_email:
        raise RuntimeError("SMTP_FROM_EMAIL must be configured to send asset notifications.")
    if not settings.smtp_host:
        send_brevo_email(recipient, subject, text_body, html_body)
        return
    message = EmailMessage()
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message["Subject"] = subject
    message["Message-ID"] = message_id
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=20) as smtp:
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            smtp.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            smtp.ehlo()
            if settings.smtp_use_tls:
                smtp.starttls(context=context)
                smtp.ehlo()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            smtp.send_message(message)


def share_url(token: str | None) -> str:
    if not settings.public_base_url:
        raise RuntimeError("ASSET_MANAGEMENT_PUBLIC_BASE_URL must point to SourcePoint's public hostname.")
    return f"{settings.public_base_url.rstrip('/')}/asset-management-share/{quote(token or '', safe='')}"


def message_for(event_type: str, payload: dict, asset: Asset) -> tuple[str | None, str, str, str] | None:
    safe_name = html.escape(asset.name)
    safe_code = html.escape(asset.asset_code)
    safe_link = html.escape(share_url(asset.share_token), quote=True) if event_type != "asset.cancelled" else ""
    if event_type == "asset.assignment.created":
        recipient = payload.get("assignee_email")
        if not recipient:
            return None
        subject = f"Asset assigned: {asset.name} ({asset.asset_code})"
        intro = f"{safe_name} ({safe_code}) has been assigned to you."
        action = "Review the asset details and handover terms using this secure link:"
    elif event_type == "asset.sale_terms.requested":
        recipient = payload.get("buyer_email") or payload.get("email")
        if not recipient:
            return None
        subject = f"Action required: accept terms for {asset.name}"
        intro = f"You are listed as the buyer of {safe_name} ({safe_code})."
        action = "Review the sale terms and confirm acceptance using this secure link:"
    elif event_type == "asset.delivery_receipt.requested":
        recipient = payload.get("buyer_email")
        if not recipient:
            return None
        subject = f"Asset sale receipt: {asset.name} ({asset.asset_code})"
        intro = f"The sale terms for {safe_name} ({safe_code}) were accepted."
        action = "Open the asset document to view the recorded acceptance and sale details:"
    elif event_type == "asset.cancelled":
        recipient = payload.get("recipient_email")
        if not recipient:
            return None
        subject = f"Asset allocation cancelled: {asset.name}"
        intro = f"The asset allocation or sale for {safe_name} ({safe_code}) has been cancelled."
        reason = html.escape(payload.get("reason") or "No reason was provided.")
        action = f"Reason: {reason}"
    else:
        return None

    text_body = f"{intro}\n\n{action}"
    if event_type != "asset.cancelled":
        text_body += f"\n{share_url(asset.share_token)}"
    html_body = (
        '<div style="font-family:Arial,sans-serif;max-width:560px;margin:20px auto;color:#20333b">'
        '<div style="background:#173743;color:white;padding:16px 20px;border-radius:10px 10px 0 0;font-weight:bold">SourcePoint · Asset Management</div>'
        f'<div style="border:1px solid #e1e8e9;padding:24px;border-radius:0 0 10px 10px"><p>{intro}</p>'
        f'<p>{action}</p>'
        + (f'<p><a href="{safe_link}" style="background:#087e82;color:#fff;padding:11px 15px;border-radius:6px;text-decoration:none;display:inline-block">Open asset document</a></p>' if event_type != "asset.cancelled" else "")
        + '<p style="font-size:11px;color:#78878c;margin-top:24px">If you believe this email reached you in error, contact SourcePoint.</p></div></div>'
    )
    return recipient, subject, text_body, html_body


def claim_batch(limit: int = 20) -> list[tuple[int, str, int, dict]]:
    now = datetime.now(timezone.utc)
    claimed = []
    with SessionLocal() as db:
        events = db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.published_at.is_(None), OutboxEvent.available_at <= now)
            .order_by(OutboxEvent.created_at, OutboxEvent.id)
            .with_for_update(skip_locked=True)
            .limit(limit)
        ).all()
        for event in events:
            event.attempts += 1
            event.available_at = now + timedelta(seconds=900)
            event.last_error = None
            claimed.append((event.id, event.event_type, event.aggregate_id, dict(event.payload)))
        db.commit()
    return claimed


def dispatch(event_id: int, event_type: str, aggregate_id: int, payload: dict) -> None:
    with SessionLocal() as db:
        event = db.get(OutboxEvent, event_id)
        asset = db.get(Asset, aggregate_id)
        if event is None or event.published_at is not None:
            return
        if asset is None:
            event.published_at = datetime.now(timezone.utc)
            event.last_error = "Skipped: asset record no longer exists."
            db.commit()
            return
        if event_type == "asset.assignment.created" and (
            payload.get("assignee_sourcepoint_id") != asset.assigned_to_id
            or payload.get("share_token") != asset.share_token
            or asset.asset_action != "assigned"
        ):
            event.published_at = datetime.now(timezone.utc)
            event.last_error = "Skipped: assignment or share link changed before email delivery."
            db.commit()
            return
        if event_type == "asset.sale_terms.requested" and (
            (payload.get("share_token") and payload.get("share_token") != asset.share_token)
            or payload.get("buyer_email", payload.get("email")) != asset.sold_to_email
            or asset.asset_action != "sold"
        ):
            event.published_at = datetime.now(timezone.utc)
            event.last_error = "Skipped: sale recipient or share link changed before email delivery."
            db.commit()
            return
        if event_type == "asset.delivery_receipt.requested" and (
            asset.asset_action != "sold"
            or not asset.sale_terms_accepted_at
            or payload.get("buyer_email") != asset.sold_to_email
        ):
            event.published_at = datetime.now(timezone.utc)
            event.last_error = "Skipped: sale acceptance or recipient changed before receipt delivery."
            db.commit()
            return
        try:
            prepared = message_for(event_type, payload, asset)
            if prepared is None:
                event.published_at = datetime.now(timezone.utc)
                event.last_error = "Skipped: notification recipient is missing or event type is not handled."
                db.commit()
                logger.warning("outbox_skipped event_id=%s type=%s", event_id, event_type)
                return
            recipient, subject, text_body, html_body = prepared
            message_id = f"<asset-event-{event_id}@sourcepoint>"
            send_email(recipient, subject, text_body, html_body, message_id)
            event.published_at = datetime.now(timezone.utc)
            event.last_error = None
            if event_type == "asset.sale_terms.requested":
                asset.sale_terms_email_sent_at = datetime.now(timezone.utc)
            elif event_type == "asset.delivery_receipt.requested":
                asset.delivery_receipt_sent_at = datetime.now(timezone.utc)
            db.add(AssetEvent(
                asset_id=asset.id,
                event_type="notification.sent",
                actor_name="Asset notification worker",
                summary=f"{event_type} email sent to {recipient}.",
                details={"outbox_event_id": event_id, "message_id": message_id},
            ))
            db.commit()
            logger.info("outbox_sent event_id=%s type=%s", event_id, event_type)
        except Exception as exc:
            db.rollback()
            retry = db.get(OutboxEvent, event_id)
            if retry is not None and retry.published_at is None:
                retry.last_error = str(exc)[:2000]
                retry.available_at = datetime.now(timezone.utc) + timedelta(
                    seconds=min(3600, 2 ** min(retry.attempts, 11))
                )
                db.commit()
            logger.exception("outbox_delivery_failed event_id=%s type=%s", event_id, event_type)


def run() -> None:
    logger.info("asset outbox worker started")
    while True:
        batch = claim_batch()
        if not batch:
            time.sleep(max(settings.outbox_poll_seconds, 1))
            continue
        for event_id, event_type, aggregate_id, payload in batch:
            dispatch(event_id, event_type, aggregate_id, payload)


if __name__ == "__main__":
    run()
