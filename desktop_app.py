#!/usr/bin/env python3
"""
Florida Class 6A Football Analytics - Desktop Application Runner
Launches the local analytics engine and opens either a native desktop window (via pywebview)
or opens in the default web browser.
"""

import os
import signal
import socket
import sys
import threading
import time
import webbrowser
import uvicorn
from app import app, API_PASSKEY


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def find_available_port(default_port: int = 8000) -> int:
    port = default_port
    while is_port_in_use(port):
        port += 1
    return port


class ServerThread(threading.Thread):
    def __init__(self, host: str, port: int):
        super().__init__(daemon=True)
        self.host = host
        self.port = port
        self.config = uvicorn.Config(
            app=app,
            host=self.host,
            port=self.port,
            log_level="warning",
            access_log=False,
            loop="asyncio",
        )
        self.server = uvicorn.Server(config=self.config)

    def run(self):
        self.server.run()

    def stop(self):
        self.server.should_exit = True


def main():
    force_browser = "--browser" in sys.argv or os.environ.get("FLORIDA6A_BROWSER") == "1"
    port = find_available_port(8000)
    server_url = f"http://127.0.0.1:{port}/dashboard"

    print("=" * 64)
    print("🏈 FLORIDA CLASS 6A FOOTBALL ANALYTICS & SCOUTING PLATFORM")
    print("=" * 64)
    print(f"Local Server:    {server_url}")
    print(f"Interactive API: http://127.0.0.1:{port}/docs")
    print(f"Team Passkey:    {API_PASSKEY}")
    print("=" * 64)

    # Start FastAPI server in background thread
    server = ServerThread("127.0.0.1", port)
    server.start()

    # Wait briefly for server socket readiness
    max_wait = 20
    for _ in range(max_wait):
        if is_port_in_use(port):
            break
        time.sleep(0.1)

    # Determine whether to use pywebview or default browser
    use_webview = False
    if not force_browser:
        try:
            import webview
            use_webview = True
        except ImportError:
            use_webview = False

    if use_webview:
        try:
            import webview
            print("🚀 Launching native desktop window...")
            webview.create_window(
                title="Florida Class 6A Football Analytics",
                url=server_url,
                width=1280,
                height=840,
                min_size=(960, 600),
                confirm_close=False,
            )
            webview.start()
            print("Closing application...")
            server.stop()
            sys.exit(0)
        except Exception as e:
            print(f"Native desktop window unavailable ({e}). Falling back to browser...")

    # Fallback to system browser
    print(f"🌐 Opening dashboard in browser: {server_url}")
    webbrowser.open(server_url)
    print("Press Ctrl+C to shut down the application.")

    def signal_handler(sig, frame):
        print("\nShutting down Florida 6A Football Analytics...")
        server.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        while server.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down Florida 6A Football Analytics...")
        server.stop()
        sys.exit(0)


if __name__ == "__main__":
    main()
