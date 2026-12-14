"""Pack committed sources and a separately built, credential-free frontend."""

import argparse
import hashlib
import io
import subprocess as s
import tarfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("dist", type=Path)
parser.add_argument("archive", type=Path)
args = parser.parse_args()
assert (args.dist / "index.html").is_file()
rev = s.check_output(["git", "rev-parse", "HEAD"]).decode().strip()
archive = args.archive
with tarfile.open(archive, "x:gz", compresslevel=3) as out:
    lines = []

    def add(name, b, mode=0o644):
        t = tarfile.TarInfo(name)
        t.size = len(b)
        t.mtime = 0
        t.uid = 0
        t.gid = 0
        t.uname = ""
        t.gname = ""
        t.mode = 0o755 if name.endswith(".sh") else mode
        out.addfile(t, io.BytesIO(b))
        lines.append(hashlib.sha256(b).hexdigest() + "  " + name + "\n")

    raw = s.check_output(
        [
            "git",
            "-c",
            "core.autocrlf=false",
            "archive",
            "--format=tar",
            rev,
            "src",
            "deploy/rc",
            "config/sigforge_risk.yaml",
            "config/sigforge_regime_models.yaml",
            "config/sigforge_regime_weights.yaml",
            "tools/ops/public_market_capture.py",
            "tools/ops/sqlite_snapshot.py",
            "pyproject.toml",
            "scripts/research/research_campaign.py",
            "docs/governance/2026-12-13-research-campaign.json",
        ]
    )
    with tarfile.open(fileobj=io.BytesIO(raw)) as inp:
        for t in inp:
            if t.isfile():
                assert not t.name.endswith((".key", ".env", ".db", ".pem"))
                add(t.name, inp.extractfile(t).read())
    for p in sorted((args.dist).rglob("*")):
        if p.is_file():
            add("ui/" + p.relative_to(args.dist).as_posix(), p.read_bytes())
    add("REVISION", (rev + "\n").encode())
    add("SHA256SUMS", "".join(lines).encode())
print(
    len(lines), archive.stat().st_size, hashlib.sha256(archive.read_bytes()).hexdigest()
)
