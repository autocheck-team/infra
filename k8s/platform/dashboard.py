"""Publish the Prometheus panels of the project's existing Grafana dashboard."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
board = json.loads((root / "deploy/monitoring/grafana/dashboards/autocheck.json").read_text())
board["panels"] = [p for p in board["panels"] if p.get("datasource", {}).get("type") != "loki"]
print(json.dumps({
    "apiVersion": "v1", "kind": "ConfigMap",
    "metadata": {"name": "autocheck-dashboard", "namespace": "autocheck"},
    "data": {"autocheck.json": json.dumps(board, ensure_ascii=False)},
}))
