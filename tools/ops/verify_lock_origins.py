"""Offline provenance only. Never used to qualify a current checkout."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path(__file__).resolve().parents[2]
ORIGINS = {
    "h-lowvol-1w-preregistration": "e6bb89a4262eba73cc7d837234a227d9c3893c03",
    "holdout-batch-1-preregistration": "730751a9b19d9fcff61c27edf4ba9d52aa6bffaa",
    "holdout-batch-2-preregistration": "e4066512a6fb44cc3cc626871d59f75a6dc4bc9e",
    "unit-amendment": "ce3ec9643e784f0cf67151474c54c00f4d68f353",
}


def fingerprint(raw):
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def compare(label, rev):
    def original(path):
        return subprocess.check_output(["git", "--no-replace-objects", "cat-file", "blob",
                                        f"{rev}:{path}"], cwd=ROOT)

    path = f"docs/audits/2026-11-04-{label}-lock.json"
    raw = original(path)
    if fingerprint(raw) != fingerprint((ROOT / path).read_bytes()):
        raise ValueError(f"lock changed: {path}")
    files = json.loads(raw)["files"]
    if not files:
        raise ValueError(path)
    for name, expected in files.items():
        if fingerprint(original(name)) != expected:
            raise ValueError(f"historical mismatch: {rev}:{name}")
    drift = [f for f, expected in files.items()
             if not (ROOT / f).is_file() or fingerprint((ROOT / f).read_bytes()) != expected]
    return dict(lock=path, revision=rev, original_matches=len(files), worktree_drift=drift)


if __name__ == "__main__":
    print(json.dumps([compare(*item) for item in ORIGINS.items()], indent=2))
