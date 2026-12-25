"""Starts Roblox Macro Hub: runs the newest downloaded version, or the built-in one."""
import gc
import hashlib
import os
import re
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.platform == "win32":
    UPDATES = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "RobloxMacroHub")
else:
    UPDATES = os.path.expanduser("~/Library/Application Support/RobloxMacroHub")
FAILED = os.path.join(UPDATES, "failed.txt")
os.environ["MACRO_HUB_LAUNCHER"] = os.path.abspath(__file__)
os.environ["MACRO_HUB_UPDATES"] = UPDATES


def read(path):
    """Version number, code and fingerprint of one copy of the app."""
    try:
        with open(path, "rb") as file:
            code = file.read()
        return int(re.search(rb"^VERSION = (\d+)", code, re.M)[1]), code, hashlib.sha256(code).hexdigest()
    except (OSError, TypeError):
        return -1, b"", ""


def run(path, code):
    module = types.ModuleType("hub_app")
    module.__file__ = path
    exec(compile(code, path, "exec"), module.__dict__)
    return module.main()


def start():
    built_in = os.path.join(HERE, "hub_app.py")
    update = os.path.join(UPDATES, "hub_app.py")
    version, code, _ = read(built_in)
    new_version, new_code, fingerprint = read(update)
    if new_version > version:
        try:
            with open(FAILED, encoding="utf-8") as file:
                failed = file.read().split()
        except OSError:
            failed = []
        if fingerprint not in failed:
            try:
                return run(update, new_code)
            except Exception:  # a bad update: remember it and use the built-in version
                with open(FAILED, "a", encoding="utf-8") as file:
                    file.write(fingerprint + "\n")
    return run(built_in, code)


while start():
    gc.collect()  # clear the old window before opening the new one
