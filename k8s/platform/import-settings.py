"""One-time import from an existing, trusted Compose deployment. Never log values."""
import json
import secrets
import subprocess
from pathlib import Path


def save(name, values):
    data = {"kind": "Secret", "apiVersion": "v1", "metadata": {"name": name},
            "type": "Opaque", "stringData": values}
    result = subprocess.run(["kubectl", "-n", "autocheck", "create", "-f", "-"],
                            input=json.dumps(data).encode(), capture_output=True)
    if result.returncode:
        raise SystemExit(f"Could not create {name}. Check namespace and existing secrets.")
    print(f"Created {name}")


services = json.loads(subprocess.check_output(
    ["docker", "compose", "config", "--format", "json"]))["services"]
for service, name in [("postgres", "postgres-env"), ("keycloak", "keycloak-env"), ("api", "backend-env")]:
    save(name, services[service]["environment"])
save("s3-config", {"s3.json": Path("infra/deploy/seaweedfs/s3.json").read_text()})
save("grafana-login", {"password": secrets.token_urlsafe(32)})
