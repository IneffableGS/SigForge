"""Run only in a disposable offline Linux sandbox with a verified archive."""

import hashlib
import json
import os
import shutil
import subprocess as s
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request as u
from pathlib import Path

import datetime as dt
import ipaddress
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec


def context(tmp):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name(
        [x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "isolated-only")]
    )
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=1))
        .not_valid_after(now + dt.timedelta(minutes=15))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    (Path(tmp) / "local.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (Path(tmp) / "local.key").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return ssl.create_default_context(cafile=tmp + "/local.crt")


inputs = Path(sys.argv[1]).resolve(strict=True)
if os.getuid() == 0 or not __debug__:
    raise RuntimeError("unprivileged sandbox with assertions required")
with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    with tarfile.open(inputs / "rc.tar.gz") as ar:
        ar.extractall(filter="data")
    for line in Path("SHA256SUMS").read_text().splitlines():
        d, p = line.split("  ")
        assert hashlib.sha256(Path(p).read_bytes()).hexdigest() == d
    print(Path("REVISION").read_text(), flush=True)
    s.run(
        [sys.executable, "-IB", "tools/ops/sqlite_snapshot.py", "self-test"], check=True
    )
    ctx = context(tmp)
    Path("tls").mkdir()
    Path("public").mkdir()
    for f, t in [
        ("local.crt", "clients.crt"),
        ("local.crt", "server.crt"),
        ("local.key", "server.key"),
    ]:
        shutil.copy(f, "tls/" + t)
    ctx.load_cert_chain("local.crt", "local.key")
    for name in ["campaign.json", "live.json"]:
        shutil.copy(inputs / name, "public/" + name)

    def get(route, verb="GET", client=ctx):
        req = u.Request("https://127.0.0.1:18371/" + route, method=verb)
        try:
            with u.urlopen(req, timeout=3, context=client) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    for i in range(2):
        start = time.monotonic()
        p = s.Popen([sys.executable, "-IB", "deploy/rc/serve.py", tmp])
        try:
            for _ in range(120):
                if p.poll() != None:
                    raise RuntimeError(p.returncode)
                try:
                    code, _ = get("symbols")
                    assert code == 200, code
                    break
                except OSError:
                    time.sleep(0.25)
            else:
                raise TimeoutError()
            print("ready", time.monotonic() - start, flush=True)
            # D02 regression check: observer startup must NEVER generate synthetic models or DBs.
            assert not list(Path(tmp).rglob("*.joblib")), "unexpected joblib model created by observer"
            assert not list((Path(tmp) / "observer").rglob("*.db")) if (Path(tmp) / "observer").exists() else True
            try:
                get("health", client=ssl.create_default_context(cafile="local.crt"))
            except (OSError, __import__("http").client.RemoteDisconnected):
                pass
            else:
                raise AssertionError("no client cert")
            assert get("health")[0] == 200
            index = get("ui/react/")[1].decode()
            asset = index.split('src="/ui/react/assets/')[1].split('"')[0]
            assert len(get("ui/react/assets/" + asset)[1]) > 100000
            for bad in [
                "trade",
                "orders",
                "symbols?debug=1",
                "ui/react/observation/server.key",
                "ui/react/assets/%2e%2e/%2e%2e/tls/server.key",
            ]:
                assert get(bad)[0] in (404, 403), bad
            assert get("symbols", "POST")[0] == 403
            for name in ["campaign.json", "live.json"]:
                url = "ui/react/observation/" + name
                assert json.loads(get(url)[1]) == json.loads(
                    (inputs / name).read_bytes()
                )
            file = Path("public/live.json")
            file.write_bytes(b"{}")
            assert get(url)[0] == 503
            shutil.copy(inputs / "live.json", file)
            assert get(url)[0] == 200
            for n in range(101):
                assert get("symbols")[0] == 200
                if n in (0, 100):
                    print(
                        n,
                        next(
                            x
                            for x in Path("/proc/" + str(p.pid) + "/status")
                            .read_text()
                            .splitlines()
                            if x.startswith("VmRSS")
                        ),
                        flush=True,
                    )
        finally:
            if p.poll() is None:
                if not i:
                    p.kill()
                else:
                    p.terminate()
                print("exit", p.wait(timeout=15), flush=True)
    print("PASS", flush=True)
