from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import TradingConfig
from .live_session import LiveTradingSession
from .market import load_bars_from_csv
from .market_data import YahooIndiaMarketFeed
from .replay import build_replay_payload


def serve_ui(
    data_path: str,
    host: str = "127.0.0.1",
    port: int = 8000,
    capital: float = 1_000_000.0,
    min_confidence: float = 0.55,
    live: bool = False,
    step_seconds: float = 0.75,
    market_source: str = "sample",
) -> None:
    config = TradingConfig(initial_capital=capital, min_signal_confidence=min_confidence)
    market_feed = None
    if live and market_source == "yahoo":
        market_feed = YahooIndiaMarketFeed(config.symbols)
        bars = market_feed.bootstrap_bars()
    else:
        bars = load_bars_from_csv(data_path)
    payload = None if live else build_replay_payload(config, bars)
    session = LiveTradingSession(config, bars, step_seconds=step_seconds, market_feed=market_feed) if live else None
    if session:
        session.start()
    page_name = "live.html" if live else "index.html"
    index_html = (Path(__file__).resolve().parents[2] / "web" / page_name).read_text(encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        replay_payload = payload
        live_session = session
        page_html = index_html

        def _send_json(self, body: dict) -> None:
            encoded = json.dumps(body).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def _send_html(self, body: str) -> None:
            encoded = body.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in {"/", "/index.html"}:
                self._send_html(self.page_html)
                return
            if parsed.path == "/api/mode":
                self._send_json({"mode": "live" if self.live_session else "replay"})
                return
            if parsed.path == "/api/replay":
                if not self.replay_payload:
                    self.send_error(HTTPStatus.NOT_FOUND, "Replay mode unavailable")
                    return
                self._send_json(self.replay_payload)
                return
            if parsed.path == "/api/state":
                if not self.live_session:
                    self.send_error(HTTPStatus.NOT_FOUND, "Live mode unavailable")
                    return
                self._send_json(self.live_session.snapshot())
                return
            if parsed.path == "/api/control":
                if not self.live_session:
                    self.send_error(HTTPStatus.NOT_FOUND, "Live mode unavailable")
                    return
                action = parse_qs(parsed.query).get("action", [""])[0]
                if action == "toggle":
                    self.live_session.toggle_play()
                elif action == "pause":
                    self.live_session.pause()
                elif action == "resume":
                    self.live_session.resume()
                elif action == "reset":
                    self.live_session.reset()
                elif action == "step":
                    self.live_session.step_once()
                self._send_json(self.live_session.snapshot())
                return
            if parsed.path == "/health":
                self._send_json({"ok": True})
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"UI server running at http://{host}:{port}")
    print(f"Replay loaded from {data_path}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if session:
            session.shutdown()
        server.server_close()
