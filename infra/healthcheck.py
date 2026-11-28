"""Container readiness probe; no third-party dependencies."""
import json
import os
from urllib.request import urlopen


def main() -> None:
    port = int(os.environ.get("PORT", "8001"))
    with urlopen(f"http://127.0.0.1:{port}/health", timeout=8) as response:
        data = json.load(response)
    if data.get("status") != "ok" or data.get("gtfs_linhas", 0) <= 0:
        raise SystemExit("API sem índice GTFS disponível")


if __name__ == "__main__":
    main()
