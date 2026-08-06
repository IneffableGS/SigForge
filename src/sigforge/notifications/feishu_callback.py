"""Feishu inbound callback adapter (WP-04).

Chain enforced here:

    Feishu Callback
        -> signature / token verification (fail-closed)
        -> schema validation
        -> replay / event idempotency
        -> Approval Action mapping (confirm / reject only)
        -> existing confirm / reject chain (injected by caller)

This adapter deliberately has no OMS / Exchange / Risk / Safety imports and
no execution capability of its own: it only translates a verified callback
into a ``confirm_action`` / ``reject_action`` invocation on the existing
approval chain. The caller (API route) injects those actions, and the existing
ApprovalManager atomicity + Intent Submission Ledger remain the execution
safety boundary.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from dataclasses import dataclass
from typing import Any, Callable, Mapping

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FeishuCallbackConfig:
    """Credentials required to authenticate inbound Feishu callbacks.

    Both values should be configured for the secure setup:
    * ``verification_token``  - Feishu event subscription "Verification Token",
      used to answer ``url_verification`` challenges.
    * ``encrypt_key``         - Feishu event subscription "Encrypt Key", used
      to verify the ``X-Lark-Signature`` header on event callbacks.

    Unconfigured callbacks are rejected (fail-closed).
    """

    verification_token: str = ""
    encrypt_key: str = ""

    @classmethod
    def from_env(cls) -> "FeishuCallbackConfig":
        from sigforge.core.config.settings import load_provider_env_settings

        env = load_provider_env_settings()
        return cls(
            verification_token=env.feishu_verification_token,
            encrypt_key=env.feishu_encrypt_key,
        )

    @property
    def configured(self) -> bool:
        """Business callbacks require both token and encrypt key."""
        return bool(self.verification_token and self.encrypt_key)


def compute_lark_signature(
    timestamp: str,
    nonce: str,
    body: bytes,
    encrypt_key: str,
) -> str:
    """Feishu event callback signature (must use the raw, pre-decryption body).

    signature = sha256(timestamp + nonce + encrypt_key + raw_body).hexdigest()
    """

    data = f"{timestamp}{nonce}{encrypt_key}".encode("utf-8") + body
    return hashlib.sha256(data).hexdigest()


def verify_lark_signature(
    body: bytes,
    headers: Mapping[str, str],
    encrypt_key: str,
) -> bool:
    """Verify ``X-Lark-Signature`` against raw body. Fail-closed on missing headers."""

    timestamp = headers.get("x-lark-request-timestamp", "")
    nonce = headers.get("x-lark-request-nonce", "")
    signature = headers.get("x-lark-signature", "")
    if not timestamp or not nonce or not signature:
        return False
    expected = compute_lark_signature(timestamp, nonce, body, encrypt_key)
    return hmac.compare_digest(expected, signature)


@dataclass
class CallbackResult:
    """Normalized outcome of processing one inbound callback.

    status:
      * ``ok``       - processed and forwarded to the approval chain
      * ``ignored``  - duplicate event / already processed (idempotent no-op)
      * ``rejected`` - authentication, schema or action mapping failure
    """

    status: str
    response: Any = None
    reason: str = ""
    event_key: str = ""


def _extract_action(payload: dict) -> tuple[str, str, str | None, str | None] | None:
    """Map a verified payload to (approval_id, action, actor, event_id).

    Supports the two inbound shapes used by Feishu approval flows:
      * event message style: {"approval_id", "action", "actor", "event_id"}
      * card button callback: {"action": {"value": {...}}, "operator": {"open_id"}}
    """

    approval_id = payload.get("approval_id")
    action = payload.get("action")
    if isinstance(approval_id, str) and isinstance(action, str):
        return approval_id, action, payload.get("actor"), payload.get("event_id")

    action_block = payload.get("action")
    if isinstance(action_block, dict):
        value = action_block.get("value")
        if (
            isinstance(value, dict)
            and isinstance(value.get("approval_id"), str)
            and isinstance(value.get("action"), str)
        ):
            operator = payload.get("operator") or {}
            event_id = value.get("event_id") or action_block.get("event_id")
            return (
                value["approval_id"],
                value["action"],
                operator.get("open_id"),
                event_id,
            )
    return None


class FeishuCallbackAdapter:
    """Verify, dedupe and map inbound Feishu callbacks to approval actions.

    The adapter itself never executes trades. ``confirm_action`` and
    ``reject_action`` must be wired by the caller to the existing approval
    chain (e.g. ``confirm_and_ensure_outcome`` / ``pipeline.reject``).
    """

    def __init__(
        self,
        config: FeishuCallbackConfig,
        *,
        confirm_action: Callable[..., Any] | None = None,
        reject_action: Callable[..., Any] | None = None,
        idempotency_check: Callable[[str], bool] | None = None,
        idempotency_record: Callable[[str, str, str, str | None], bool] | None = None,
    ) -> None:
        self.config = config
        self.confirm_action = confirm_action
        self.reject_action = reject_action
        # Lightweight in-memory dedupe hook (tests / single-process adapters).
        self.idempotency_check = idempotency_check
        # Persistence-backed dedupe hook (event_key, approval_id, action, actor).
        # Only the first insert wins; failures must surface (fail-closed).
        self.idempotency_record = idempotency_record

    def handle(self, payload: Any, headers: Mapping[str, str]) -> CallbackResult:
        """Process an already-decoded payload (no signature enforcement)."""

        if not isinstance(payload, dict):
            return CallbackResult(status="rejected", reason="invalid_payload")

        if payload.get("type") == "url_verification":
            return self._handle_url_verification(payload)

        extracted = _extract_action(payload)
        if extracted is None:
            logger.warning("feishu callback: unsupported payload shape")
            return CallbackResult(status="rejected", reason="unsupported_payload")
        approval_id, action, actor, event_id = extracted

        if action not in {"confirm", "reject"}:
            logger.warning("feishu callback: unknown action %r", action)
            return CallbackResult(status="rejected", reason="unknown_action")

        event_key = f"feishu:{event_id}" if event_id else f"feishu:{approval_id}:{action}"
        dedup_result = self._dedupe(event_key, approval_id, action, actor)
        if dedup_result is not None:
            return dedup_result

        if action == "confirm":
            if self.confirm_action is None:
                logger.error("feishu callback: confirm_action not wired")
                return CallbackResult(status="rejected", reason="confirm_not_wired")
            try:
                response = self.confirm_action(approval_id, actor)
            except Exception as exc:  # noqa: BLE001
                logger.exception("feishu callback: confirm action failed")
                return CallbackResult(status="rejected", reason=f"confirm_failed:{exc}")
        else:
            if self.reject_action is None:
                logger.error("feishu callback: reject_action not wired")
                return CallbackResult(status="rejected", reason="reject_not_wired")
            try:
                response = self.reject_action(approval_id, actor, reason="feishu")
            except Exception as exc:  # noqa: BLE001
                logger.exception("feishu callback: reject action failed")
                return CallbackResult(status="rejected", reason=f"reject_failed:{exc}")

        return CallbackResult(status="ok", response=response, event_key=event_key)

    def handle_raw(
        self,
        raw_body: bytes,
        headers: Mapping[str, str],
    ) -> CallbackResult:
        """HTTP-facing entry: signature verification then dispatch.

        URL verification is answered with the token check only (Feishu sends it
        without signature headers); every other callback requires a valid
        ``X-Lark-Signature`` (fail-closed when unconfigured or invalid).
        """

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            logger.warning("feishu callback: invalid JSON body")
            return CallbackResult(status="rejected", reason="invalid_json")

        if isinstance(payload, dict) and payload.get("type") == "url_verification":
            return self.handle(payload, headers)

        if not self.config.configured:
            logger.error("feishu callback: not configured (fail-closed)")
            return CallbackResult(status="rejected", reason="callback_not_configured")

        if not verify_lark_signature(raw_body, headers, self.config.encrypt_key):
            logger.warning("feishu callback: signature verification failed")
            return CallbackResult(status="rejected", reason="invalid_signature")

        return self.handle(payload, headers)

    def _handle_url_verification(self, payload: dict) -> CallbackResult:
        if payload.get("token") != self.config.verification_token:
            logger.warning("feishu callback: url_verification token mismatch")
            return CallbackResult(status="rejected", reason="invalid_verification_token")
        challenge = payload.get("challenge")
        if not isinstance(challenge, str) or not challenge:
            return CallbackResult(status="rejected", reason="missing_challenge")
        return CallbackResult(status="ok", response={"challenge": challenge})

    def _dedupe(
        self,
        event_key: str,
        approval_id: str,
        action: str,
        actor: str | None,
    ) -> CallbackResult | None:
        """Return a result when the event was already processed, else None."""

        if self.idempotency_record is not None:
            try:
                first = self.idempotency_record(event_key, approval_id, action, actor)
            except Exception:  # noqa: BLE001
                # Persistence failure is not "already processed": fail-closed so
                # the caller can surface a retryable error instead of losing the event.
                logger.exception("feishu callback: idempotency record failed")
                return CallbackResult(status="rejected", reason="idempotency_record_failed")
            if not first:
                logger.info("feishu callback: duplicate event ignored key=%s", event_key)
                return CallbackResult(status="ignored", event_key=event_key)
            return None

        if self.idempotency_check is not None:
            try:
                first = self.idempotency_check(event_key)
            except Exception:  # noqa: BLE001
                logger.exception("feishu callback: idempotency check failed")
                return CallbackResult(status="rejected", reason="idempotency_check_failed")
            if not first:
                logger.info("feishu callback: duplicate event ignored key=%s", event_key)
                return CallbackResult(status="ignored", event_key=event_key)
        return None
