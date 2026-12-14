#!/bin/sh
# Atomic rollback to a previously installed release under $HOME/sigforge/releases/.
set -eu
umask 077
test "$(id -u)" != 0
base="$HOME/sigforge"
if [ "${1:-}" != "" ]; then
    target="$1"
elif [ -f "$base/previous.target" ]; then
    target="$(cat "$base/previous.target")"
else
    echo "No rollback target specified and $base/previous.target missing." >&2
    exit 2
fi
case "$target" in "$base/releases/"*) ;; *) echo "Invalid rollback target: $target" >&2; exit 2;; esac
test -d "$target"
test -x "$target/venv/bin/python"
(cd "$target" && sha256sum -c --quiet SHA256SUMS)
"$target/venv/bin/python" -Im pip check
ln -s "$target" "$base/rollback-$$"
mv -Tf "$base/rollback-$$" "$base/current"
ln -sfn "$base/current/deploy/rc/sigforge-observer.service" "$HOME/.config/systemd/user/sigforge-observer.service"
echo "Rolled back current -> $target"
