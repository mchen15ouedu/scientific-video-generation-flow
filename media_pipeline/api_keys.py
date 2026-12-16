"""The creator's free index keys: from the process environment, else from the Windows user environment.

A process inherits its environment when it starts. A key the creator saves as a
Windows user environment variable after Claude Code started is missing from every
command Claude Code runs. So on Windows, a key missing from the process environment
is read from the user environment in the registry (`HKCU\\Environment`), and no
restart is needed.

A key is never shown: not in a message, a log, a record or the CLI's output. Only
whether it is set, and where it came from.

Tests replace `_user_environment`, the one function that reads the registry.
"""

from __future__ import annotations

import os
import sys

PROCESS = "process environment"  # where a key came from: the environment this process started with
USER = "Windows user environment"  # where a key came from: HKCU\Environment, saved after the process started


def get(name: str) -> str | None:
    """The key in the environment variable `name`, or None when neither environment holds one."""
    return os.environ.get(name) or _user_environment(name) or None


def source(name: str) -> str | None:
    """Where the key in `name` comes from (`PROCESS` or `USER`), or None when it isn't set."""
    if os.environ.get(name):
        return PROCESS
    if _user_environment(name):
        return USER
    return None


def _user_environment(name: str) -> str | None:
    """The user environment variable `name` as saved in the registry, or None (also off Windows)."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    if not isinstance(value, str):
        return None
    if kind == winreg.REG_EXPAND_SZ:
        value = winreg.ExpandEnvironmentStrings(value)
    return value.strip() or None
