"""Generate local-only, random credentials on first setup. Preserve an existing .env."""
from pathlib import Path
import secrets

target = Path(__file__).resolve().parents[1] / ".env"
if not target.exists():
    with target.open("x", encoding="utf8") as out:
        out.write(f"JWT_SECRET={secrets.token_urlsafe(48)}\n")
        out.write(f"POSTGRES_PASSWORD={secrets.token_hex(24)}\n")
        for role in ["admin", "analyst"]:
            out.write(f"{role.upper()}_EMAIL={role}@retailiq.local\n")
            out.write(f"{role.upper()}_PASSWORD={secrets.token_urlsafe(14)}\n")
print("Local login credentials are in .env. Keep this file private.")
