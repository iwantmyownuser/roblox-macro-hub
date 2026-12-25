"""Run after changing hub_app.py: raises its version and writes version.json."""
import hashlib
import json
import re

with open("hub_app.py", encoding="utf-8") as file:
    code = file.read()
version = int(re.search(r"^VERSION = (\d+)", code, re.M)[1]) + 1
code = re.sub(r"^VERSION = \d+", f"VERSION = {version}", code, count=1, flags=re.M)
with open("hub_app.py", "w", encoding="utf-8", newline="\n") as file:
    file.write(code)
with open("version.json", "w", encoding="utf-8", newline="\n") as file:
    json.dump({"version": version, "sha256": hashlib.sha256(code.encode()).hexdigest()}, file)
print("Version", version)
