from getpass import getpass
from pathlib import Path

from argon2 import PasswordHasher

path = Path(__file__).resolve().parents[1] / ".env"
password = getpass("Local reader password (12+ characters): ")
if not 12 <= len(password) <= 512 or password != getpass("Confirm password: "):
    raise SystemExit("Check length or confirmation.")
lines = path.read_text(encoding="utf8").splitlines() if path.exists() else []
lines = [line for line in lines if not line.strip().startswith("READER_PASSWORD_HASH=")]
lines.append("READER_PASSWORD_HASH=" + PasswordHasher().hash(password))
path.write_text("\n".join(lines) + "\n", encoding="utf8")
