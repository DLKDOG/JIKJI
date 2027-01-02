"""Zero-Dependency HTTP Server for `JIKJI Data Collection Console (:8091)`.

Runs natively on `/usr/bin/python3` (`stdlib ThreadingHTTPServer`) across `DGX Spark`, `Jetson Orin`,
and contributor laptops with zero PEP-668 package installation friction and zero motor authority.
"""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from modules.data.console.console_service import DataConsoleService

FRONTEND_HTML = Path(__file__).resolve().parent / "frontend" / "index.html"


def make_data_console_handler(service: DataConsoleService) -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8") or "{}")

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            route = parsed.path

            if route in ("/", "/index.html"):
                html = FRONTEND_HTML.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return

            if route == "/api/health":
                self._send_json(200, {"status": "ok", "motor_authority": False, "data_root": str(service.data_root)})
                return

            if route == "/api/bootstrap":
                # Fast <50ms bootstrap: return full staging metadata immediately without blocking on 84x PNG decodes!
                self._send_json(
                    200,
                    {
                        "plan": service.get_plan_and_progress(),
                        "pendant": service.query_pendant_status(timeout_sec=0.25),
                        "staging": service.list_staging_sessions(fast_meta_only=True),
                        "clips": service.list_extracted_clips(),
                        "health": service.get_dataset_health(),
                    },
                )
                return

            if route == "/api/pendant/status":
                self._send_json(200, service.query_pendant_status())
                return

            if route == "/api/staging":
                self._send_json(200, {"sessions": service.list_staging_sessions()})
                return

            if route == "/api/clips":
                self._send_json(200, {"clips": service.list_extracted_clips()})
                return

            if route == "/api/dataset_health":
                self._send_json(200, service.get_dataset_health())
                return

            if route == "/api/image":
                qs = parse_qs(parsed.query)
                rel = (qs.get("rel") or [""])[0]
                try:
                    png_fp = service.resolve_safe_png(rel)
                except FileNotFoundError as exc:
                    self._send_json(404, {"error": str(exc)})
                    return
                data = png_fp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(data)
                return

            self._send_json(404, {"error": f"Unknown GET route: {route}"})

        def do_POST(self) -> None:  # noqa: N802
            route = urlparse(self.path).path
            try:
                body = self._read_json()
                if route == "/api/pendant/prepare_session":
                    self._send_json(200, service.prepare_pendant_session(body))
                elif route == "/api/pendant/stop_session":
                    self._send_json(200, service.stop_pendant_session())
                elif route == "/api/clips/project_k3":
                    self._send_json(200, service.apply_k3_click(body))
                elif route == "/api/clips/qa_verdict":
                    self._send_json(200, service.set_clip_qa_verdict(body))
                elif route == "/api/processors/run":
                    self._send_json(200, service.run_processor_job(body))
                else:
                    self._send_json(404, {"error": f"Unknown POST route: {route}"})
            except Exception as exc:  # noqa: BLE001
                self._send_json(400, {"ok": False, "error": str(exc)})

        def log_message(self, fmt: str, *args: object) -> None:
            return

    return _Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JIKJI Data Collection & K=3 Labeling Console (:8091).")
    parser.add_argument("--bind", default="127.0.0.1", help="Bind address (default: 127.0.0.1; use 0.0.0.0 for LAN)")
    parser.add_argument("--port", type=int, default=8091, help="HTTP port (default: 8091)")
    parser.add_argument("--data-root", type=Path, default=None, help="Override $JIKJI_DATA_ROOT")
    parser.add_argument("--plan-yaml", type=Path, default=None, help="Override config/data_collection_plan.yaml")
    parser.add_argument("--pendant-url", default=None, help="RoboPendant URL (default: http://127.0.0.1:8090)")
    args = parser.parse_args(argv)

    service = DataConsoleService(
        data_root=args.data_root,
        plan_yaml_path=args.plan_yaml,
        pendant_url=args.pendant_url,
    )
    server = ThreadingHTTPServer((args.bind, args.port), make_data_console_handler(service))
    print(f"[JIKJI Data Console] http://{args.bind}:{args.port} (data_root={service.data_root}, motor_authority=False)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
