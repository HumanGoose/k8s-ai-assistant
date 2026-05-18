import os
import json
from qdrant_client import QdrantClient
import ollama

# Mock client
# Swap this import to use a real kubectl client when deploying to a live cluster
from agent.mock_client import MockClusterClient

COLLECTION_NAME = "korrupt-logs"
EMBEDDING_MODEL = "nomic-embed-text"

_mock = MockClusterClient()


def get_cluster_overview() -> dict:
    return {
        "success": True,
        "output": _mock.get_pods(all_namespaces=True),
        "command": "kubectl get pods -A -o wide"
    }

def describe_pod(pod_name: str, namespace: str = "default") -> dict:
    return {
        "success": True,
        "output": _mock.describe_pod(pod_name, namespace),
        "command": f"kubectl describe pod {pod_name} -n {namespace}"
    }

def get_pod_logs(pod_name: str, namespace: str = "default", previous: bool = False) -> dict:
    return {
        "success": True,
        "output": _mock.get_logs(pod_name, namespace),
        "command": f"kubectl logs {pod_name} -n {namespace}"
    }

def get_events(namespace: str = "default") -> dict:
    return {
        "success": True,
        "output": _mock.get_events(namespace),
        "command": f"kubectl get events -n {namespace} --sort-by='.lastTimestamp'"
    }


def run_kubectl(command: str) -> dict:
    """
    Routes raw kubectl command strings to the mock client.
    Keeps the terminal input box in app.py working.
    """
    parts = command.strip().split()
    if not parts:
        return {"success": False, "output": "Empty command", "command": ""}

    allowed = ["get", "describe", "logs", "top", "explain"]
    if parts[0] not in allowed:
        return {
            "success": False,
            "output": f"Command '{parts[0]}' is not allowed. Only read commands are permitted.",
            "command": command
        }

    try:
        output = _route_command(parts)
        return {"success": True, "output": output, "command": f"kubectl {command}"}
    except Exception as e:
        return {"success": False, "output": str(e), "command": f"kubectl {command}"}


def _route_command(parts: list[str]) -> str:
    """Parse kubectl command parts and call the right mock method."""
    verb = parts[0]

    if verb == "get":
        resource = parts[1] if len(parts) > 1 else ""
        ns = _extract_namespace(parts)
        all_ns = "-A" in parts or "--all-namespaces" in parts

        if resource == "pods":
            return _mock.get_pods(namespace=ns, all_namespaces=all_ns)
        elif resource == "nodes":
            return _mock.get_nodes()
        elif resource in ("events",):
            return _mock.get_events(namespace=ns)
        elif resource in ("deployments", "deploy"):
            return _mock.get_deployments(namespace=ns)
        else:
            return _mock.cluster_summary()

    elif verb == "describe":
        resource = parts[1] if len(parts) > 1 else ""
        name = parts[2] if len(parts) > 2 else ""
        ns = _extract_namespace(parts) or "default"

        if resource == "pod":
            return _mock.describe_pod(name, ns)
        else:
            return f"describe {resource} is not supported in mock mode"

    elif verb == "logs":
        filtered = [p for p in parts[1:] if not p.startswith("-")]
        pod_name = filtered[0] if filtered else ""
        ns = _extract_namespace(parts) or "default"
        return _mock.get_logs(pod_name, ns)

    else:
        return _mock.cluster_summary()


def _extract_namespace(parts: list[str]) -> str | None:
    """Pull the value after -n or --namespace from a command part list."""
    for flag in ("-n", "--namespace"):
        if flag in parts:
            idx = parts.index(flag)
            if idx + 1 < len(parts):
                return parts[idx + 1]
    return None


def search_knowledge_base(query: str, limit: int = 3) -> list[dict]:
    try:
        qdrant = QdrantClient(
            url=os.getenv("QDRANT_URL"),
            api_key=os.getenv("QDRANT_API_KEY")
        )

        response = ollama.embeddings(
            model=EMBEDDING_MODEL,
            prompt=query
        )
        query_vector = response["embedding"]

        results = qdrant.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,
            limit=limit
        ).points

        return [
            {
                "score": round(r.score, 4),
                "label": r.payload.get("label"),
                "pod": r.payload.get("pod"),
                "text": r.payload.get("text", "")[:500]
            }
            for r in results
        ]
    except Exception as e:
        return [{"error": str(e)}]