"""Arkham x402 free tier: SIWX sign-in (verified signature), payment refused, snapshots stored."""

import base64
import json
import sqlite3

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from sigforge.layer1_data.sources import arkham_x402 as ax

SOLANA = "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"
INFO = {"domain": "api.arkm.com", "uri": ax.NETWORKS_STATUS_URL, "version": "1", "chainId": "eip155:8453",
        "type": "eip191", "nonce": "n0nce", "issuedAt": "2026-10-26T15:12:45.308Z",
        "expirationTime": "2026-10-26T15:17:45.308Z", "statement": "Sign in to verify your wallet identity"}
STATUS = {"bitcoin": {"chain": "bitcoin", "price": 80346, "volume": 2.5e10, "marketCap": 1.6e12, "tip": 920000,
                      "transfers": 1.2e9, "gasFee": None, "asOf": {"transfers": "2026-10-26T15:13:41Z"}},
          "base": {"chain": "base", "price": 2325.82, "transfers": 1.37e10, "gasFee": 0.0126}}


def _challenge(accepts=None, chains=None):
    return {"x402Version": 2, "error": "SIWX authentication required", "accepts": accepts or [],
            "extensions": {"sign-in-with-x": {"info": INFO, "supportedChains": chains if chains is not None else [
                {"chainId": "eip155:8453", "type": "eip191"}, {"chainId": SOLANA, "type": "ed25519"}]}}}


def _server(challenge, in_header=True, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        proof = request.headers.get(ax.SIWX_HEADER)
        if proof is None:
            if in_header:
                encoded = base64.b64encode(json.dumps(challenge).encode()).decode()
                return httpx.Response(402, headers={"payment-required": encoded}, json={})
            return httpx.Response(402, json=challenge)
        data = json.loads(base64.b64decode(proof))
        if seen is not None:
            seen.append(data)
        public = Ed25519PublicKey.from_public_bytes(ax.b58decode(data["address"]))
        public.verify(ax.b58decode(data["signature"]), ax.siws_message(data, data["address"]).encode())
        return httpx.Response(200, json=STATUS)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return lambda url, headers: client.post(url, json={}, headers=headers)


def test_signs_in_with_verified_signature_and_stores_snapshot(tmp_path):
    seen = []
    store = ax.ArkhamFreeStore(tmp_path / "a.db")
    assert ax.sync_network_status(store, _server(_challenge(), seen=seen)) == {"rows": 2}
    assert seen[0]["chainId"] == SOLANA and seen[0]["type"] == "ed25519" and seen[0]["nonce"] == "n0nce"
    with sqlite3.connect(store.path) as conn:
        rows = {r[0]: r[1:] for r in conn.execute(
            "SELECT chain, price, transfers, gas_fee, transfers_as_of FROM arkham_network_status")}
    assert rows["bitcoin"] == (80346.0, 1.2e9, None, "2026-10-26T15:13:41Z")
    assert rows["base"][0] == 2325.82


def test_challenge_in_body_is_accepted(tmp_path):
    store = ax.ArkhamFreeStore(tmp_path / "a.db")
    assert ax.sync_network_status(store, _server(_challenge(), in_header=False))["rows"] == 2


def test_payment_or_missing_solana_sign_in_is_refused(tmp_path):
    store = ax.ArkhamFreeStore(tmp_path / "a.db")
    with pytest.raises(ax.SignInRefused, match="payment"):
        ax.sync_network_status(store, _server(_challenge(accepts=[{"scheme": "exact", "amount": "200000"}])))
    with pytest.raises(ax.SignInRefused, match="ed25519"):
        ax.sync_network_status(store, _server(_challenge(chains=[{"chainId": "eip155:8453", "type": "eip191"}])))
    with sqlite3.connect(store.path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM arkham_network_status").fetchone()[0] == 0


def test_rejected_sign_in_is_an_error(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(402, json=_challenge())))
    with pytest.raises(ax.SignInRefused, match="rejected"):
        ax.sync_network_status(ax.ArkhamFreeStore(tmp_path / "a.db"),
                               lambda url, headers: client.post(url, json={}, headers=headers))


def test_siws_message_and_base58():
    key = Ed25519PrivateKey.generate()
    assert ax.b58decode(ax.b58encode(b"\0\0abc")) == b"\0\0abc"
    msg = ax.siws_message(dict(INFO, chainId=SOLANA), "Addr")
    assert msg.splitlines()[:4] == ["api.arkm.com wants you to sign in with your Solana account:", "Addr", "",
                                    INFO["statement"]]
    assert "Chain ID: 5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp" in msg and "Resources:" not in msg
    assert json.loads(base64.b64decode(ax.siwx_header(_challenge(), key)))["type"] == "ed25519"
