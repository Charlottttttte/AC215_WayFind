"""Render two GKE Deployments and their Services as a Kubernetes List."""
import json
import sys

items = []
for name, image in zip(("api", "web"), sys.argv[1:], strict=True):
    web = name == "web"
    labels = {"app": name}
    meta = {"name": name, "namespace": "wayfind"}
    container = {
        "name": name, "image": image, "ports": [{"containerPort": 8080}],
        "resources": {"requests": {"cpu": "500m" if web else "1",
                                   "memory": "512Mi" if web else "4Gi"}},
        "securityContext": {"allowPrivilegeEscalation": False, "runAsNonRoot": True,
                            "capabilities": {"drop": ["ALL"]}},
        "readinessProbe": {"httpGet": {"path": "/health", "port": 8080},
                           "timeoutSeconds": 5, "periodSeconds": 10},
    }
    if web:
        container["env"] = [{"name": "SEARCH_API_URL", "value": "http://api:8080/api/search"}]
    pod = {"automountServiceAccountToken": False, "containers": [container]}
    items.append({"apiVersion": "apps/v1", "kind": "Deployment", "metadata": meta,
                  "spec": {"replicas": 1, "progressDeadlineSeconds": 900,
                           "selector": {"matchLabels": labels},
                           "template": {"metadata": {"labels": labels}, "spec": pod}}})
    items.append({"apiVersion": "v1", "kind": "Service", "metadata": meta,
                  "spec": {"selector": labels, "type": "LoadBalancer" if web else "ClusterIP",
                           "ports": [{"port": 80 if web else 8080, "targetPort": 8080}]}})
print(json.dumps({"apiVersion": "v1", "kind": "List", "items": items}, indent=2))
