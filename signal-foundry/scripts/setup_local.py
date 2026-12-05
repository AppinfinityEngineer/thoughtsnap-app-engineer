"""Create ignored local secrets without printing them or overwriting existing values."""

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
path = ROOT / ".env"
content = (
    path.read_text(encoding="utf-8")
    if path.exists()
    else (ROOT / ".env.example").read_text(encoding="utf-8")
)
lines = content.splitlines()
for key, size in (("SECRET_KEY", 48), ("ADMIN_PASSWORD", 24)):
    found = False
    for index, line in enumerate(lines):
        if line.startswith(key + "="):
            found = True
            if not line.split("=", 1)[1].strip():
                lines[index] = key + "=" + secrets.token_urlsafe(size)
    if not found:
        lines.append(key + "=" + secrets.token_urlsafe(size))
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Local .env ready. Open it privately to read ADMIN_PASSWORD. Existing values were preserved.")
