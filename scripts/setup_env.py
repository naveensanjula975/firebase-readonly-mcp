"""Generate local development keys once. Never print or overwrite them."""
import os
import secrets
from pathlib import Path


def main() -> None:
    template = Path(".env.example").read_text(encoding="utf-8")
    for name in ("MCP_API_KEY", "CURSOR_SIGNING_KEY"):
        template = template.replace(f"{name}=\n", f"{name}={secrets.token_urlsafe(48)}\n")
    try:
        fd = os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Existing .env preserved")
        return
    with os.fdopen(fd, "w") as stream:
        stream.write(template)
    print("Created .env for the emulator")


if __name__ == "__main__":
    main()
