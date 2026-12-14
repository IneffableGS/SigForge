#!/bin/sh
# Run from a separately verified, freshly extracted release as an unprivileged user.
# Supports offline cold install when WHEELHOUSE=/path/to/wheels is provided.
set -eu
umask 077
test "$(id -u)" != 0
test -f SHA256SUMS
sha256sum -c --quiet SHA256SUMS
base="$HOME/sigforge"
case "$PWD" in "$base/releases/"*) ;; *) exit 2;; esac
test ! -e venv
python3.12 -m venv venv
if [ -n "${WHEELHOUSE:-}" ]; then
    test -d "$WHEELHOUSE"
    venv/bin/python -Im pip install --no-index --find-links "$WHEELHOUSE" --only-binary=:all: -r deploy/rc/linux.txt
else
    venv/bin/python -Im pip install --only-binary=:all: -r deploy/rc/linux.txt
fi
venv/bin/python -Im pip check
mkdir -p "$base/state/tls" "$base/state/public" "$base/state/observer" "$HOME/.config/systemd/user"
if [ -L "$base/current" ]; then
    prev="$(readlink "$base/current")"
    printf '%s\n' "$prev" > "$base/previous.target"
fi
ln -s "$PWD" "$base/new-$$"
mv -Tf "$base/new-$$" "$base/current"
ln -sfn "$base/current/deploy/rc/sigforge-observer.service" "$HOME/.config/systemd/user/sigforge-observer.service"
echo "Installed cleanly and verified via pip check. Configure mTLS before starting."
