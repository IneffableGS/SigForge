"""Launch or supervise a background subprocess without console attachment or shell quoting bugs."""
from __future__ import annotations

import subprocess
import sys


def main(argv: list[str]) -> int:
    logged_exec = False
    if argv and argv[0] == "--exec-logged":
        logged_exec = True
        argv = argv[1:]
    if len(argv) < 4:
        print("usage: launch_detached.py [--exec-logged] <out_log> <err_log> <workdir> <exe> [args...]", file=sys.stderr)
        return 2
    out_path, err_path, workdir, exe, *cmd_args = argv

    if logged_exec:
        # Used inside Win32_Process.Create so logs go straight to files with no visible console window.
        with open(out_path, "wb") as fout, open(err_path, "wb") as ferr:
            proc = subprocess.Popen(
                [exe, *cmd_args],
                cwd=workdir,
                stdin=subprocess.DEVNULL,
                stdout=fout,
                stderr=ferr,
            )
            return proc.wait()

    if sys.platform == "win32":
        detached = 0x00000008  # DETACHED_PROCESS
        new_group = 0x00000200  # CREATE_NEW_PROCESS_GROUP
        no_window = 0x08000000  # CREATE_NO_WINDOW
        breakaway = 0x01000000  # CREATE_BREAKAWAY_FROM_JOB
        base_flags = detached | new_group | no_window
        with open(out_path, "wb") as fout, open(err_path, "wb") as ferr:
            try:
                proc = subprocess.Popen(
                    [exe, *cmd_args],
                    cwd=workdir,
                    stdin=subprocess.DEVNULL,
                    stdout=fout,
                    stderr=ferr,
                    creationflags=base_flags | breakaway,
                    close_fds=True,
                )
            except OSError:
                proc = subprocess.Popen(
                    [exe, *cmd_args],
                    cwd=workdir,
                    stdin=subprocess.DEVNULL,
                    stdout=fout,
                    stderr=ferr,
                    creationflags=base_flags,
                    close_fds=True,
                )
    else:
        with open(out_path, "wb") as fout, open(err_path, "wb") as ferr:
            proc = subprocess.Popen(
                [exe, *cmd_args],
                cwd=workdir,
                stdin=subprocess.DEVNULL,
                stdout=fout,
                stderr=ferr,
                start_new_session=True,
                close_fds=True,
            )
    print(proc.pid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
