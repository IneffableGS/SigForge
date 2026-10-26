"""Arkham x402 free tier: ``/networks/status`` snapshots via SIWX sign-in. Data only.

Arkham's x402 service (https://api.arkm.com/x402, checked 2026-10-26) charges
per request, except ``/chains``, ``/networks/status`` and ``/arkm/circulating``,
which are free behind a Sign-In-With-X wallet signature. Only
``/networks/status`` is research-relevant: per chain the native-token price,
24h volume, market cap, chain tip, cumulative transfer count and gas fee.

The sign-in identity is a fresh ed25519 (Solana) key generated in memory for
each run: it holds no funds, is never written, and the code only ever signs a
SIWX sign-in message. A challenge that asks for payment instead of sign-in is
refused (``SignInRefused``) and nothing is stored.
"""
from __future__ import annotations

import base64
import json
import sqlite3
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

NETWORKS_STATUS_URL = "https://api.arkm.com/x402/networks/status"
SIWX_HEADER = "SIGN-IN-WITH-X"
SIWX_TYPE = "ed25519"

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS arkham_network_status (
    snapshot_at TEXT NOT NULL, chain TEXT NOT NULL,
    price REAL, volume_24h REAL, market_cap REAL, tip REAL, transfers REAL, gas_fee REAL,
    transfers_as_of TEXT, payload TEXT NOT NULL,
    PRIMARY KEY (snapshot_at, chain)
);
"""


class SignInRefused(RuntimeError):
    """The server did not offer a SIWX sign-in we can answer, or rejected ours."""


def b58encode(raw: bytes) -> str:
    n = int.from_bytes(raw, "big")
    out = ""
    while n:
        n, rem = divmod(n, 58)
        out = _B58[rem] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + out


def b58decode(text: str) -> bytes:
    n = 0
    for ch in text:
        n = n * 58 + _B58.index(ch)
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    return b"\0" * (len(text) - len(text.lstrip("1"))) + body


def challenge_from(headers: Any, body: bytes) -> dict:
    """The x402 challenge: the ``payment-required`` header (base64 JSON), else the JSON body."""
    encoded = headers.get("payment-required")
    if encoded:
        return json.loads(base64.b64decode(encoded + "=" * (-len(encoded) % 4)))
    return json.loads(body)


def siws_message(info: dict, address: str) -> str:
    """CAIP-122 sign-in message for a Solana account (x402 sign-in-with-x extension)."""
    lines = [f"{info['domain']} wants you to sign in with your Solana account:", address, ""]
    if info.get("statement"):
        lines += [info["statement"], ""]
    lines += [f"URI: {info['uri']}", f"Version: {info['version']}",
              f"Chain ID: {info['chainId'].split(':', 1)[1]}", f"Nonce: {info['nonce']}",
              f"Issued At: {info['issuedAt']}"]
    if info.get("expirationTime"):
        lines.append(f"Expiration Time: {info['expirationTime']}")
    if info.get("resources"):
        lines += ["Resources:", *(f"- {r}" for r in info["resources"])]
    return "\n".join(lines)


def siwx_header(challenge: dict, key: Ed25519PrivateKey) -> str:
    """Base64 JSON proof answering a sign-in-only challenge; refuses anything that wants payment."""
    if challenge.get("accepts"):
        raise SignInRefused("challenge asks for payment; only free sign-in is allowed")
    ext = (challenge.get("extensions") or {}).get("sign-in-with-x")
    chains = [c for c in (ext or {}).get("supportedChains", []) if c.get("type") == SIWX_TYPE]
    if not ext or not chains:
        raise SignInRefused(f"no {SIWX_TYPE} sign-in offered: {challenge.get('error')}")
    info = dict(ext["info"], chainId=chains[0]["chainId"], type=SIWX_TYPE)
    address = b58encode(key.public_key().public_bytes(serialization.Encoding.Raw,
                                                      serialization.PublicFormat.Raw))
    signature = b58encode(key.sign(siws_message(info, address).encode("utf-8")))
    proof = dict(info, address=address, signature=signature)
    return base64.b64encode(json.dumps(proof).encode("utf-8")).decode("ascii")


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_network_status(payload: dict, snapshot_at: str) -> list[tuple]:
    rows = []
    for chain, item in sorted(payload.items()):
        if not isinstance(item, dict):
            continue
        rows.append((snapshot_at, chain, _float(item.get("price")), _float(item.get("volume")),
                     _float(item.get("marketCap")), _float(item.get("tip")), _float(item.get("transfers")),
                     _float(item.get("gasFee")), (item.get("asOf") or {}).get("transfers"),
                     json.dumps(item, sort_keys=True)))
    return rows


class ArkhamFreeStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as conn:
            conn.executescript(_SCHEMA)

    def insert(self, rows: list[tuple]) -> int:
        with sqlite3.connect(self.path) as conn:
            conn.executemany("INSERT OR REPLACE INTO arkham_network_status VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        return len(rows)


def sync_network_status(store: ArkhamFreeStore, post: Callable[[str, dict], Any]) -> dict:
    """``post(url, headers)`` returns an httpx-like response (``status_code``, ``headers``, ``content``)."""
    response = post(NETWORKS_STATUS_URL, {})
    if response.status_code == 402:
        header = siwx_header(challenge_from(response.headers, response.content), Ed25519PrivateKey.generate())
        response = post(NETWORKS_STATUS_URL, {SIWX_HEADER: header})
        if response.status_code == 402:
            raise SignInRefused("sign-in rejected: HTTP 402")
    response.raise_for_status()
    rows = parse_network_status(response.json(), datetime.now(timezone.utc).isoformat())
    if not rows:
        raise SignInRefused("signed-in response had no networks")
    return {"rows": store.insert(rows)}
