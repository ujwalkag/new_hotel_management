#!/usr/bin/env python
"""
Hotel Management Desktop App — pywebview entry point.
Starts a loopback WSGI server and opens a native window.
"""

import os
import sys
import threading
import time
from urllib.error import URLError
from urllib.request import urlopen
from wsgiref.simple_server import make_server
from wsgiref.simple_server import WSGIServer
from socketserver import ThreadingMixIn

# ---------------------------------------------------------------------------
# Django bootstrap
# ---------------------------------------------------------------------------
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'hotel.settings')

import django

django.setup()

from django.core.management import call_command

from core.setup_defaults import create_default_data

# ---------------------------------------------------------------------------
# Threaded local WSGI server
# ---------------------------------------------------------------------------
_server_thread = None
_server = None


class DesktopServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True

HOST = '127.0.0.1'
PORT = 8142


def start_server():
    global _server, _server_thread
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.core.wsgi import get_wsgi_application

    _server = make_server(HOST, PORT, StaticFilesHandler(get_wsgi_application()), server_class=DesktopServer)
    _server_thread = threading.Thread(target=_server.serve_forever, daemon=True)
    _server_thread.start()
    deadline = time.monotonic() + 10
    last_error = 'No successful response'
    while time.monotonic() < deadline:
        try:
            with urlopen(f'http://{HOST}:{PORT}/auth/login/', timeout=1) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError) as exc:
            last_error = exc
        time.sleep(0.1)
    stop_server()
    raise RuntimeError(f'Desktop server failed readiness check: {last_error}')


def stop_server():
    """Stop serving and release the listening socket before returning."""
    global _server, _server_thread
    if _server is not None:
        _server.shutdown()
        _server.server_close()
    if _server_thread is not None:
        _server_thread.join(timeout=5)
    _server = None
    _server_thread = None


# ---------------------------------------------------------------------------
# pywebview callbacks
# ---------------------------------------------------------------------------
def on_closing():
    """Called when the native window is about to close."""
    stop_server()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    # 1. Run migrations
    print("[init] Running migrations …")
    call_command('migrate', fake_initial=True, verbosity=0)

    # 2. Seed default data
    print("[init] Creating default data …")
    create_default_data()

    # 3. Start Django server
    print(f"[init] Starting Django on http://{HOST}:{PORT}/ …")
    start_server()

    try:
        import webview
        window = webview.create_window(
            title='Hotel Management | होटल प्रबंधन',
            url=f'http://{HOST}:{PORT}/',
            width=1280,
            height=800,
            min_size=(1024, 600),
        )
        window.events.closing += on_closing
        webview.start()
    finally:
        stop_server()
    print("[exit] Goodbye.")
    sys.exit(0)


if __name__ == '__main__':
    main()
