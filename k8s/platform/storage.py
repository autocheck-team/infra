"""Generate prebound Retain volumes for the single-node cluster."""
import json

items = [{"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": "autocheck"}}]
for name, size in {"pgdata": 20, "keycloakdata": 4, "seaweeddata": 30,
                   "prometheus": 5, "grafana": 2, "site": 1}.items():
    pv = f"autocheck-{name}"
    capacity = {"storage": f"{size}Gi"}
    common = {"accessModes": ["ReadWriteOnce"], "storageClassName": ""}
    items.append({
        "apiVersion": "v1", "kind": "PersistentVolume", "metadata": {"name": pv},
        "spec": {
            **common, "capacity": capacity, "persistentVolumeReclaimPolicy": "Retain",
            "local": {"path": f"/var/lib/autocheck/{name}"},
            "claimRef": {"namespace": "autocheck", "name": name},
            "nodeAffinity": {"required": {"nodeSelectorTerms": [{"matchExpressions": [{
                "key": "kubernetes.io/hostname", "operator": "In", "values": ["homeserver"]
            }]}]}}
        }
    })
    items.append({
        "apiVersion": "v1", "kind": "PersistentVolumeClaim",
        "metadata": {"namespace": "autocheck", "name": name},
        "spec": {**common, "volumeName": pv, "resources": {"requests": capacity}}
    })
print(json.dumps({"apiVersion": "v1", "kind": "List", "items": items}))
