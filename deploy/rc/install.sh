#!/bin/sh
# Run from a separately verified, freshly extracted release as an unprivileged user.
set -eu
umask 077
test "$(id -u)" != 0
test -f SHA256SUMS
sha256sum -c --quiet SHA256SUMS
base="$HOME/sigforge"
case "$PWD" in "$base/releases/"*) ;; *) exit 2;; esac
test ! -e venv
python3.12 -m venv venv
venv/bin/python -Im pip install --only-binary=:all: -r deploy/rc/linux.txt
venv/bin/python -Im pip check
mkdir -p "$base/state/tls" "$HOME/.config/systemd/user"
ln -s "$PWD" "$base/new-$$"
mv -Tf "$base/new-$$" "$base/current"
ln -sfn "$base/current/deploy/rc/sigforge-observer.service" "$HOME/.config/systemd/user/sigforge-observer.service"
echo "Installed only. Configure mTLS before starting."
