import json
import os
from typing import Optional

MOCK_DATA_PATH = os.path.join(os.path.dirname(__file__), "mock_cluster.json")


class MockClusterClient:
    """
    Mimics a real kubectl client by reading from mock_cluster.json.
    Drop-in replacement for any class that wraps subprocess kubectl calls.

    Usage:
        client = MockClusterClient()
        print(client.get_pods())
        print(client.get_pods(namespace="production"))
        print(client.get_logs("payment-service-7d9f6b8c5-wr3nt"))
    """

    def __init__(self, data_path: str = MOCK_DATA_PATH):
        with open(data_path) as f:
            self._state = json.load(f)

    # ------------------------------------------------------------------ #
    #  kubectl get nodes
    # ------------------------------------------------------------------ #
    def get_nodes(self) -> str:
        lines = ["NAME                STATUS   ROLES           AGE   VERSION"]
        for n in self._state["nodes"]:
            lines.append(
                f"{n['name']:<30} {n['status']:<8} {n['roles']:<15} {n['age']:<5} {n['version']}"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    #  kubectl get pods [-n namespace | -A]
    # ------------------------------------------------------------------ #
    def get_pods(self, namespace: Optional[str] = None, all_namespaces: bool = False) -> str:
        pods = self._state["pods"]
        if namespace:
            pods = [p for p in pods if p["namespace"] == namespace]

        if all_namespaces:
            lines = ["NAMESPACE     NAME                                       READY   STATUS             RESTARTS   AGE"]
            for p in pods:
                lines.append(
                    f"{p['namespace']:<13} {p['name']:<42} {p['ready']:<7} {p['status']:<18} {p['restarts']:<10} {p['age']}"
                )
        else:
            lines = ["NAME                                       READY   STATUS             RESTARTS   AGE"]
            for p in pods:
                lines.append(
                    f"{p['name']:<42} {p['ready']:<7} {p['status']:<18} {p['restarts']:<10} {p['age']}"
                )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    #  kubectl logs <pod>
    # ------------------------------------------------------------------ #
    def get_logs(self, pod_name: str, namespace: Optional[str] = None, previous: bool = False) -> str:
        pod = self._find_pod(pod_name, namespace)
        if not pod:
            return f"Error from server (NotFound): pods \"{pod_name}\" not found"
        logs = pod.get("logs", [])
        if not logs:
            return f"No logs available for pod {pod_name}"
        return "\n".join(logs)

    # ------------------------------------------------------------------ #
    #  kubectl describe pod <pod>
    # ------------------------------------------------------------------ #
    def describe_pod(self, pod_name: str, namespace: Optional[str] = None) -> str:
        pod = self._find_pod(pod_name, namespace)
        if not pod:
            return f"Error from server (NotFound): pods \"{pod_name}\" not found"

        d = pod.get("describe", {})
        lines = [
            f"Name:         {pod['name']}",
            f"Namespace:    {pod['namespace']}",
            f"Node:         {pod.get('node') or '<none>'}",
            f"Status:       {pod['status']}",
            "",
            "Containers:",
            f"  Image:          {d.get('image', 'unknown')}",
            f"  CPU Request:    {d.get('cpu_request', 'N/A')}",
            f"  Memory Request: {d.get('memory_request', 'N/A')}",
            f"  CPU Limit:      {d.get('cpu_limit', 'N/A')}",
            f"  Memory Limit:   {d.get('memory_limit', 'N/A')}",
        ]

        if d.get("last_state"):
            lines += ["", f"  Last State:     {d['last_state']}"]

        if d.get("env_vars"):
            lines += ["", "  Environment:"]
            for ev in d["env_vars"]:
                lines.append(f"    {ev}")

        if d.get("conditions"):
            lines += ["", "Conditions:"]
            for c in d["conditions"]:
                lines.append(f"  {c}")

        if d.get("events"):
            lines += ["", "Events:"]
            for ev in d["events"]:
                lines.append(f"  {ev}")

        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    #  kubectl get events [-n namespace]
    # ------------------------------------------------------------------ #
    def get_events(self, namespace: Optional[str] = None) -> str:
        events = self._state["events"]
        if namespace:
            events = [e for e in events if e["namespace"] == namespace]

        lines = ["NAMESPACE     LAST SEEN   TYPE      REASON             OBJECT                                     MESSAGE"]
        for e in events:
            msg = e["message"][:80] + "..." if len(e["message"]) > 80 else e["message"]
            lines.append(
                f"{e['namespace']:<13} {e['age']:<11} {e['type']:<9} {e['reason']:<18} {e['object']:<42} {msg}"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    #  kubectl get deployments [-n namespace]
    # ------------------------------------------------------------------ #
    def get_deployments(self, namespace: Optional[str] = None) -> str:
        deployments = self._state["deployments"]
        if namespace:
            deployments = [d for d in deployments if d["namespace"] == namespace]

        lines = ["NAME                NAMESPACE     READY   UP-TO-DATE   AVAILABLE   AGE"]
        for d in deployments:
            lines.append(
                f"{d['name']:<19} {d['namespace']:<13} {d['ready']:<7} {d['up_to_date']:<12} {d['available']:<11} {d['age']}"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    #  Cluster summary — useful for the agent's first tool call
    # ------------------------------------------------------------------ #
    def cluster_summary(self) -> str:
        pods = self._state["pods"]
        total = len(pods)
        running = sum(1 for p in pods if p["status"] == "Running")
        issues = total - running

        unhealthy = [p for p in pods if p["status"] != "Running"]
        issue_lines = "\n".join(
            f"  🔴 {p['name']} ({p['namespace']}) — {p['status']}, restarts: {p['restarts']}"
            for p in unhealthy
        )

        return (
            f"Cluster: korrupt-demo\n"
            f"Nodes: {len(self._state['nodes'])} Ready\n"
            f"Pods: {running}/{total} healthy\n"
            f"Issues detected: {issues}\n\n"
            f"Unhealthy pods:\n{issue_lines}"
        )

    def _find_pod(self, pod_name: str, namespace: Optional[str] = None):
        for p in self._state["pods"]:
            if p["name"] == pod_name:
                if namespace is None or p["namespace"] == namespace:
                    return p
        return None


_client = MockClusterClient()


def mock_kubectl_get_pods(namespace: str = None, all_namespaces: bool = False) -> str:
    """Replacement for: kubectl get pods [-n namespace | -A]"""
    return _client.get_pods(namespace=namespace, all_namespaces=all_namespaces)


def mock_kubectl_get_nodes() -> str:
    """Replacement for: kubectl get nodes"""
    return _client.get_nodes()


def mock_kubectl_logs(pod_name: str, namespace: str = None) -> str:
    """Replacement for: kubectl logs <pod>"""
    return _client.get_logs(pod_name, namespace)


def mock_kubectl_describe_pod(pod_name: str, namespace: str = None) -> str:
    """Replacement for: kubectl describe pod <pod>"""
    return _client.describe_pod(pod_name, namespace)


def mock_kubectl_get_events(namespace: str = None) -> str:
    """Replacement for: kubectl get events [-n namespace]"""
    return _client.get_events(namespace)


def mock_kubectl_get_deployments(namespace: str = None) -> str:
    """Replacement for: kubectl get deployments [-n namespace]"""
    return _client.get_deployments(namespace)


def mock_cluster_summary() -> str:
    """Returns a high-level cluster health summary"""
    return _client.cluster_summary()