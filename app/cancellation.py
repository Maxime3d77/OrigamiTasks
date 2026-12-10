"""Stop only the process group created for this remote invocation."""
import shlex
import time


def duration(seconds):
    seconds=max(0,int(seconds))
    hours, remainder=divmod(seconds,3600)
    minutes, seconds=divmod(remainder,60)
    return (f'{hours} h ' if hours else '')+(f'{minutes:02d} min ' if hours or minutes else '')+f'{seconds:02d} s'


# Python is already required by the Ansible runner. No shared PID file,
# pkill, sudo or command interpolation into Python source is used.
REMOTE_WRAPPER = """
import os, select, signal, subprocess, sys, time
p = subprocess.Popen(['/bin/bash', '-c', sys.argv[1]], stdin=subprocess.DEVNULL,
                     start_new_session=True)
def stop():
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
        except ProcessLookupError:
            break
        except PermissionError:
            return 125
        if sig == signal.SIGTERM:
            time.sleep(2)
    try:
        p.wait(timeout=3)
    except subprocess.TimeoutExpired:
        return 125
    return 130
while True:
    # Observe stop before checking exit; never signal a reaped process group.
    readable, _, _ = select.select([sys.stdin], [], [], 0.1)
    if readable:
        data = sys.stdin.readline()
        if not data or data.strip() == 'cancel':
            sys.exit(stop())
    code = p.poll()
    if code is not None:
        sys.exit(code if code >= 0 else 128-code)
"""


def remote_command(command):
    return 'python3 -u -c '+shlex.quote(REMOTE_WRAPPER)+' '+shlex.quote(command)


def ssh_remote_command(command):
    # Older Linux targets may not have Python 3. Preserve normal execution
    # there, but do not claim remote cancellation was confirmed.
    return 'if command -v python3 >/dev/null 2>&1; then exec '+remote_command(command)+'; else '+command+'; fi'


def elapsed(start):
    return max(0,int(time.monotonic()-start)) if start is not None else 0
