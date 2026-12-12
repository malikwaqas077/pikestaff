"""Entry point for the single-file executable (dist/PikeQuote.exe).

Double-click: starts the app on http://127.0.0.1:8000 (or the next free port),
keeps data in %LOCALAPPDATA%\\PikeQuote (or ~/.pikequote) and opens the browser.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _free_port(start: int = 8000) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("No free port between 8000 and 8049")


def main() -> None:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".pikequote")
    os.environ.setdefault("PIKE_DATA_DIR", str(base / "PikeQuote" if os.environ.get("LOCALAPPDATA") else base))
    port = int(os.environ.get("PIKE_PORT") or _free_port())
    url = f"http://127.0.0.1:{port}/"

    import uvicorn

    from app.main import create_app

    app = create_app()
    print("Pikestaff, quote builder for Pike Textiles (prototype). All costs are estimates and all history is synthetic demo data.")
    print(f"Data folder: {os.environ['PIKE_DATA_DIR']}")
    print(f"Open {url} . Close this window to stop.")
    if "--no-browser" not in sys.argv:
        threading.Thread(target=lambda: (time.sleep(2.5), webbrowser.open(url)), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
