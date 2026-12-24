"""Serve the built dashboard and API together on this machine only."""
import argparse
import asyncio
import errno
import os
import re
import socket
import subprocess
import sys
import webbrowser
from pathlib import Path

import httpx
import uvicorn
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
HOST = "127.0.0.1"
PORT = 8765  # Keep the Vite development port independent.


def open_dashboard(url: str) -> None:
    """Prefer an installed Chrome, then use the default browser."""
    if sys.platform == "win32":
        for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            if not os.environ.get(base):
                continue
            chrome = Path(os.environ[base]) / "Google/Chrome/Application/chrome.exe"
            if chrome.is_file():
                try:
                    subprocess.Popen([str(chrome), "--new-tab", url])
                    return
                except OSError:
                    continue
    if not webbrowser.open_new_tab(url):
        print(f"Open {url} in your browser.")


async def run(check: bool, no_browser: bool) -> None:
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "backend"))
    from app.main import app

    # Register static files last so the API routes take precedence.
    app.mount("/", StaticFiles(directory=DIST, html=True), name="dashboard")
    with socket.socket() as sock:
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((HOST, PORT))
        except OSError as ex:
            if ex.errno not in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
                raise
            # Never open another program's login page if the port is occupied.
            sock.bind((HOST, 0))
        url = f"http://{HOST}:{sock.getsockname()[1]}/"
        server = uvicorn.Server(uvicorn.Config(app, access_log=False))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while not server.started:
                if task.done():
                    await task
                    raise RuntimeError("RetailIQ stopped during startup.")
                await asyncio.sleep(0.05)
            async with httpx.AsyncClient(base_url=url, trust_env=False, timeout=10) as client:
                health = (await client.get("api/health")).raise_for_status()
                page = (await client.get("")).raise_for_status()
                if health.json().get("status") != "ok" or "RetailIQ" not in page.text:
                    raise RuntimeError("The database or dashboard is unavailable.")
                assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', page.text)
                if not any(asset.endswith(".js") for asset in assets):
                    raise RuntimeError("Missing dashboard scripts. Run npm run build --prefix frontend.")
                for asset in assets:
                    (await client.head(asset)).raise_for_status()
            print(f"RetailIQ ready at {url}")
            if check:
                return
            print("Keep this window open. Press Ctrl+C here to stop RetailIQ.")
            if not no_browser:
                await asyncio.to_thread(open_dashboard, url)
            await task
        finally:
            server.should_exit = True
            await task


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the local site and exit.")
    parser.add_argument("--no-browser", action="store_true", help="Only print the local URL.")
    args = parser.parse_args()
    try:
        asyncio.run(run(args.check, args.no_browser))
    except KeyboardInterrupt:
        pass
