"""Swappable transactional email adapters with local sandbox outbox storage."""

from __future__ import annotations

import html
import itertools
import json
import logging
import os
import random
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Protocol, runtime_checkable

from .types import EmailResult, IntegrationError, OutboxMessage

logger = logging.getLogger(__name__)

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_EMAIL_RE = re.compile(r"^[^@\s\r\n]+@[^@\s\r\n]+\.[^@\s\r\n]+$")
_SAFE_CATEGORY_RE = re.compile(r"[^A-Za-z0-9_-]+")
_DANGEROUS_URL_SCHEME_RE = re.compile(r"^\s*(?:javascript|vbscript|data):", re.IGNORECASE)

_ALLOWED_HTML_TAGS = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "div",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "hr",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "span",
    "strong",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
}
_VOID_HTML_TAGS = {"br", "hr"}
_DROP_CONTENT_TAGS = {"script", "style", "iframe", "object", "noscript", "svg"}
_ALLOWED_ATTRS = {
    "a": {"href", "title"},
    "table": {"cellpadding", "cellspacing", "border"},
    "td": {"colspan", "rowspan", "align"},
    "th": {"colspan", "rowspan", "align"},
    "*": {"style"},
}


class _HTMLSanitizer(HTMLParser):
    """Allowlist HTML sanitizer for safely archiving/previewing outbox HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._drop_stack: list[str] = []

    def _sanitize_style(self, raw_style: str) -> str:
        # Block CSS expressions / url() / @import vectors.
        lower = raw_style.lower()
        if any(tok in lower for tok in ("expression(", "url(", "@import", "javascript:", "behavior:")):
            return ""
        return raw_style[:500]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _DROP_CONTENT_TAGS:
            self._drop_stack.append(lower)
            return
        if self._drop_stack or lower not in _ALLOWED_HTML_TAGS:
            return

        allowed = _ALLOWED_ATTRS.get(lower, set()) | _ALLOWED_ATTRS.get("*", set())
        attr_bits: list[str] = []
        for name, value in attrs:
            attr_name = (name or "").lower()
            if attr_name not in allowed or value is None:
                continue
            if attr_name == "href":
                if _DANGEROUS_URL_SCHEME_RE.match(value):
                    continue
                if not (
                    value.startswith(("https://", "http://", "mailto:", "/"))
                    or value.startswith("#")
                ):
                    continue
            elif attr_name == "style":
                cleaned_style = self._sanitize_style(value)
                if not cleaned_style:
                    continue
                value = cleaned_style
            attr_bits.append(f' {attr_name}="{html.escape(value, quote=True)}"')

        if lower == "a" and attr_bits:
            attr_bits.append(' rel="noopener noreferrer"')

        self._parts.append(f"<{lower}{''.join(attr_bits)}>")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if self._drop_stack:
            if lower in self._drop_stack:
                while self._drop_stack:
                    popped = self._drop_stack.pop()
                    if popped == lower:
                        break
            return
        if lower in _ALLOWED_HTML_TAGS and lower not in _VOID_HTML_TAGS:
            self._parts.append(f"</{lower}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if self._drop_stack or lower not in _VOID_HTML_TAGS:
            return
        self._parts.append(f"<{lower} />")

    def handle_data(self, data: str) -> None:
        if not self._drop_stack:
            self._parts.append(html.escape(data, quote=False))

    def get_html(self) -> str:
        return "".join(self._parts)


def sanitize_email_html(raw_html: str) -> str:
    """Return allowlist-sanitized HTML safe for local outbox inspection."""
    sanitizer = _HTMLSanitizer()
    sanitizer.feed(raw_html or "")
    sanitizer.close()
    return sanitizer.get_html()


def _mask_email(addr: str) -> str:
    """Mask an email address for PII-safe log output."""
    if "@" not in addr:
        return "***"
    local, domain = addr.split("@", 1)
    prefix = local[0] if local else "*"
    return f"{prefix}***@{domain}"


def _clean_header_value(raw: str, *, field_name: str, max_len: int = 240) -> str:
    cleaned = str(raw or "").replace("\r", " ").replace("\n", " ").strip()
    if not cleaned:
        raise ValueError(f"{field_name} must be a non-empty string.")
    return cleaned[:max_len]


def _validate_email_address(raw: str, *, field_name: str = "to_email") -> str:
    cleaned = str(raw or "").strip()
    if not _EMAIL_RE.match(cleaned) or len(cleaned) > 254:
        raise ValueError(f"{field_name} is not a valid email address.")
    return cleaned


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@runtime_checkable
class EmailAdapter(Protocol):
    """Internal contract implemented by transactional email adapters."""

    def send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        category: str = "general",
    ) -> EmailResult: ...

    def list_outbox(self, limit: int = 50) -> list[OutboxMessage]: ...


class SandboxOutboxEmailAdapter:
    """Writes sanitized HTML and JSON email records into a local outbox directory."""

    def __init__(
        self,
        outbox_dir: str,
        from_email: str = "orders@pantrybridge.local",
    ) -> None:
        self.outbox_dir = Path(outbox_dir).resolve()
        self.from_email = _validate_email_address(from_email, field_name="from_email")
        self._counter = itertools.count(1)
        self._lock = threading.Lock()

    def _next_message_id(self) -> str:
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        with self._lock:
            seq = next(self._counter)
        suffix = secrets.token_hex(3)
        msg_id = f"msg_{ts}_{seq:04d}_{suffix}"
        if not _SAFE_ID_RE.match(msg_id):
            raise ValueError("Generated message id failed safety validation.")
        return msg_id

    def _contained_path(self, filename: str) -> Path:
        if not filename or "/" in filename or "\\" in filename or "\x00" in filename:
            raise ValueError("Invalid outbox filename.")
        target = (self.outbox_dir / filename).resolve()
        if not target.is_relative_to(self.outbox_dir) or target == self.outbox_dir:
            raise ValueError("Outbox path escaped configured directory.")
        return target

    def _atomic_write_text(self, target: Path, content: str) -> None:
        self.outbox_dir.mkdir(parents=True, exist_ok=True)
        temp_path = self._contained_path(f".{target.name}.{secrets.token_hex(4)}.tmp")
        try:
            temp_path.write_text(content, encoding="utf-8")
            os.replace(temp_path, target)
        finally:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass

    def send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        category: str = "general",
    ) -> EmailResult:
        recipient = _validate_email_address(to_email)
        clean_subject = _clean_header_value(subject, field_name="subject")
        clean_category = _SAFE_CATEGORY_RE.sub("_", str(category or "general").strip().lower())
        clean_category = clean_category.strip("_")[:64] or "general"

        message_id = self._next_message_id()
        created_at = _utc_now_iso()
        safe_html = sanitize_email_html(str(html_body or ""))
        clean_text = str(text_body or "")

        wrapped_html = (
            "<!doctype html>\n"
            '<html lang="en"><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" '
            'content="default-src \'none\'; style-src \'unsafe-inline\';">'
            f"<title>{html.escape(clean_subject, quote=True)}</title>"
            '<style>body{font-family:Inter,system-ui,sans-serif;background:#FAF8F4;'
            "color:#1B241E;margin:0;padding:24px;}main{max-width:640px;margin:0 auto;"
            "background:#FFFFFF;border:1px solid #E4DFD5;border-radius:8px;padding:24px;}"
            ".meta{font-size:12px;color:#5A655D;border-bottom:1px solid #E4DFD5;"
            "padding-bottom:12px;margin-bottom:16px;}</style></head><body><main>"
            f'<div class="meta"><strong>To:</strong> {html.escape(recipient)}<br>'
            f"<strong>From:</strong> {html.escape(self.from_email)}<br>"
            f"<strong>Subject:</strong> {html.escape(clean_subject)}<br>"
            f"<strong>Category:</strong> {html.escape(clean_category)} &middot; "
            f"{html.escape(created_at)}</div>"
            f"<div>{safe_html}</div>"
            "</main></body></html>"
        )

        json_path = self._contained_path(f"{message_id}.json")
        html_path = self._contained_path(f"{message_id}.html")

        record = {
            "message_id": message_id,
            "to_email": recipient,
            "subject": clean_subject,
            "category": clean_category,
            "text_body": clean_text,
            "html_body": safe_html,
            "created_at": created_at,
            "provider": "sandbox_outbox",
            "status": "stored_in_outbox",
        }
        self._atomic_write_text(html_path, wrapped_html)
        self._atomic_write_text(json_path, json.dumps(record, indent=2, sort_keys=True))

        logger.info(
            "Sandbox email stored id=%s to=%s category=%s",
            message_id,
            _mask_email(recipient),
            clean_category,
        )
        return EmailResult(
            message_id=message_id,
            to_email=recipient,
            subject=clean_subject,
            provider="sandbox_outbox",
            sandbox_mode=True,
            status="stored_in_outbox",
            outbox_path=str(json_path),
        )

    def list_outbox(self, limit: int = 50) -> list[OutboxMessage]:
        if limit <= 0 or not self.outbox_dir.exists():
            return []

        messages: list[OutboxMessage] = []
        for entry in self.outbox_dir.iterdir():
            if not entry.is_file() or entry.suffix != ".json":
                continue
            resolved = entry.resolve()
            if not resolved.is_relative_to(self.outbox_dir):
                continue
            try:
                data = json.loads(resolved.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    continue
                messages.append(
                    OutboxMessage(
                        message_id=str(data.get("message_id", entry.stem)),
                        to_email=str(data.get("to_email", "")),
                        subject=str(data.get("subject", "")),
                        category=str(data.get("category", "general")),
                        text_body=str(data.get("text_body", "")),
                        html_body=str(data.get("html_body", "")),
                        created_at=str(data.get("created_at", "")),
                        provider=str(data.get("provider", "sandbox_outbox")),
                        status=str(data.get("status", "stored_in_outbox")),
                    )
                )
            except (OSError, json.JSONDecodeError, ValueError):
                logger.warning("Skipping unreadable outbox record file=%s", entry.name)

        messages.sort(key=lambda m: (m.created_at, m.message_id), reverse=True)
        return messages[:limit]


class ResendEmailAdapter:
    """Optional live transactional email adapter for Resend via stdlib ``urllib``."""

    API_URL = "https://api.resend.com/emails"

    def __init__(
        self,
        api_key: str,
        from_email: str = "orders@pantrybridge.local",
        *,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("Resend api_key must be a non-empty string.")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive.")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative.")
        self._api_key = api_key.strip()
        self.from_email = _validate_email_address(from_email, field_name="from_email")
        self._timeout = timeout_seconds
        self._max_retries = max_retries

    def __repr__(self) -> str:
        return "ResendEmailAdapter(provider='resend', sandbox_mode=False)"

    def send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        category: str = "general",
    ) -> EmailResult:
        recipient = _validate_email_address(to_email)
        clean_subject = _clean_header_value(subject, field_name="subject")
        clean_category = _SAFE_CATEGORY_RE.sub("_", str(category or "general").strip().lower())
        clean_category = clean_category.strip("_")[:64] or "general"

        payload = {
            "from": self.from_email,
            "to": [recipient],
            "subject": clean_subject,
            "html": sanitize_email_html(str(html_body or "")),
            "text": str(text_body or ""),
            "tags": [{"name": "category", "value": clean_category}],
        }
        body_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        idem_key = f"pb_mail_{secrets.token_hex(12)}"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Idempotency-Key": idem_key,
            "User-Agent": "PantryBridge/1.0",
        }

        last_error: IntegrationError | None = None
        for attempt in range(self._max_retries + 1):
            req = urllib.request.Request(self.API_URL, data=body_bytes, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    msg_id = str(data.get("id", ""))
                    if not msg_id:
                        raise IntegrationError(
                            "RESEND_INVALID_RESPONSE",
                            "Resend API response did not include a message id.",
                        )
                    logger.info(
                        "Resend email sent id=%s to=%s category=%s",
                        msg_id,
                        _mask_email(recipient),
                        clean_category,
                    )
                    return EmailResult(
                        message_id=msg_id,
                        to_email=recipient,
                        subject=clean_subject,
                        provider="resend",
                        sandbox_mode=False,
                        status="sent",
                        outbox_path=None,
                    )
            except urllib.error.HTTPError as exc:
                status = exc.code
                retryable = status == 429 or 500 <= status < 600
                last_error = IntegrationError(
                    "RESEND_RATE_LIMITED" if status == 429 else "RESEND_API_ERROR",
                    f"Resend API request failed with HTTP {status}.",
                    retryable=retryable,
                    status_code=status,
                )
                if not retryable or attempt >= self._max_retries:
                    logger.warning(
                        "Resend send failed to=%s status=%s",
                        _mask_email(recipient),
                        status,
                    )
                    raise last_error from None
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                retryable = not isinstance(exc, json.JSONDecodeError)
                last_error = IntegrationError(
                    "RESEND_NETWORK_ERROR" if retryable else "RESEND_INVALID_RESPONSE",
                    "Resend email request encountered a network or parsing error.",
                    retryable=retryable,
                )
                if not retryable or attempt >= self._max_retries:
                    logger.warning(
                        "Resend send error to=%s type=%s",
                        _mask_email(recipient),
                        type(exc).__name__,
                    )
                    raise last_error from None

            backoff = min(4.0, (0.5 * (2**attempt)) + random.uniform(0.05, 0.25))
            time.sleep(backoff)

        assert last_error is not None
        raise last_error

    def list_outbox(self, limit: int = 50) -> list[OutboxMessage]:
        return []
