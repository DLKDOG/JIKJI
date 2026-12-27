"""JIKJI Mission Control Web Backend (`10Hz` status snapshot + Mode A/B dispatch + Task 4 confirm + Toner DB)."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from typing import Any

from modules.common.contracts.tier1_schemas import SceneSafetyStatus
from modules.control_tower.orchestrator.dispatch_manager import DispatchManager
from modules.control_tower.orchestrator.operator_gate import OperatorConfirmGate
from modules.control_tower.toner_db.repository import TonerWeightRepository

FRONTEND_INDEX = Path(__file__).resolve().parent / "frontend" / "index.html"


class MissionControlApp:
    """Dependency-free core Mission Control service (mountable in FastAPI or stdlib HTTPServer)."""

    def __init__(self, db_dir: Path | None = None) -> None:
        self.dispatcher = DispatchManager()
        self.operator_gate = OperatorConfirmGate()
        self.toner_repo = TonerWeightRepository(db_dir=db_dir)
        self.zone_h_status = SceneSafetyStatus.CLEAR

    def get_dashboard_state(self) -> dict[str, Any]:
        return {
            "vllm_online": self.dispatcher.vllm_client.is_healthy(),
            "zone_h_status": self.zone_h_status.value,
            "active_s2_token": self.operator_gate.active_s2_token,
            "recent_toner_records": self.toner_repo.list_recent(limit=8),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run JIKJI Mission Control Web UI.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8088)
    args = parser.parse_args(argv)

    app = MissionControlApp()

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/api/state":
                body = json.dumps(app.get_dashboard_state(), ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                return
            html = FRONTEND_INDEX.read_text(encoding="utf-8").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html)

    srv = HTTPServer((args.host, args.port), _Handler)
    print(f"[control_tower] JIKJI Mission Control UI active on http://{args.host}:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
