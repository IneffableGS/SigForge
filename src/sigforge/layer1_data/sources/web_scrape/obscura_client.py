from __future__ import annotations

import asyncio
import shutil
from urllib.parse import urlparse

import httpx

from sigforge.core.subproc import no_window_creation_flags
from sigforge.layer1_data.http_client import shared_ssl_context


class ObscuraFetchClient:
    """Fetch rendered page text via Obscura CLI or plain HTTP fallback."""

    def __init__(
        self,
        *,
        obscura_cmd: str = "obscura",
        timeout_sec: float = 20.0,
        allow_plain_http: bool = True,
    ) -> None:
        self._cmd = obscura_cmd.strip() or "obscura"
        self._timeout = timeout_sec
        self._allow_plain_http = allow_plain_http
        self._has_obscura = shutil.which(self._cmd) is not None

    @property
    def obscura_available(self) -> bool:
        return self._has_obscura

    async def fetch_text(self, url: str) -> str | None:
        url = url.strip()
        if not url:
            return None
        if self._has_obscura:
            text = await self._fetch_via_obscura(url)
            if text:
                return text
        if self._allow_plain_http:
            return await self._fetch_via_http(url)
        return None

    async def _fetch_via_obscura(self, url: str) -> str | None:
        proc = await asyncio.create_subprocess_exec(
            self._cmd,
            "fetch",
            url,
            "--dump",
            "text",
            "--quiet",
            "--timeout",
            str(int(self._timeout)),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            creationflags=no_window_creation_flags(),
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=self._timeout + 5)
        except TimeoutError:
            proc.kill()
            return None
        if proc.returncode != 0:
            return None
        text = (stdout or b"").decode("utf-8", errors="replace").strip()
        return text or None

    async def _fetch_via_http(self, url: str) -> str | None:
        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=self._timeout, follow_redirects=True) as client:
                resp = await client.get(url, headers={"User-Agent": "SigForge-WebScrape/1.0"})
                resp.raise_for_status()
                return resp.text[:8000]
        except Exception:
            return None


def domain_allowed(url: str, allowed_domains: list[str]) -> bool:
    if not allowed_domains:
        return True
    host = urlparse(url).netloc.lower()
    return any(host == d.lower() or host.endswith(f".{d.lower()}") for d in allowed_domains)
