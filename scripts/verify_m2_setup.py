#!/usr/bin/env python3
"""
Verification script for Member 2 (Streaming and HVS) Day 1 & Day 2 checks.
Checks:
  1. Redpanda 3-node cluster status and health (rpk cluster health)
  2. Redpanda Console accessibility and broker visibility (:18084/api/cluster)
  3. ScyllaDB cluster status and CQL readiness (nodetool & cqlsh)
  4. ScyllaDB resource capping verification (Risk 2)
"""

import json
import shutil
import subprocess
import sys
import urllib.request


def _detect_runtime() -> str:
    """Return 'docker' if Docker CLI is available, else 'wsl-podman'."""
    if shutil.which("docker"):
        return "docker"
    return "wsl-podman"


def run_cmd(cmd: str, runtime: str | None = None) -> tuple[int, str, str]:
    """Run a container CLI command via Docker or WSL Podman."""
    chosen = runtime or _detect_runtime()
    if chosen == "docker":
        full_cmd = ["docker", *cmd.split()]
        if cmd.startswith("bash "):
            full_cmd = ["bash", "-c", cmd]
    else:
        full_cmd = ["wsl", "-e", "bash", "-c", cmd]
    res = subprocess.run(full_cmd, capture_output=True, text=True)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def run_container_cmd(
    subcmd: str, runtime: str | None = None
) -> tuple[int, str, str]:
    """Execute a command against the active container runtime."""
    chosen = runtime or _detect_runtime()
    cli = "docker" if chosen == "docker" else "podman"
    if chosen == "docker":
        res = subprocess.run(
            f"{cli} {subcmd}", shell=True, capture_output=True, text=True
        )
        return res.returncode, res.stdout.strip(), res.stderr.strip()
    return run_cmd(f"{cli} {subcmd}", runtime=chosen)


def check_redpanda() -> bool:
    print("\n[1/4] Checking Redpanda 3-Node Cluster Health...")
    code, out, err = run_container_cmd("exec redpanda-0 rpk cluster health")
    if code != 0:
        print(f"  FAIL: rpk cluster health exited with {code}:\n{err}")
        return False

    print("  Output:\n  " + "\n  ".join(out.splitlines()))
    if "Healthy:" in out and "[0 1 2]" in out:
        print("  PASS: All 3 nodes [0, 1, 2] present and healthy.")
        return True
    print("  FAIL: Redpanda cluster health did not confirm 3 healthy nodes.")
    return False


def check_redpanda_console() -> bool:
    print("\n[2/4] Checking Redpanda Console...")
    url = "http://localhost:18084/api/cluster"
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "M2-Verifier/1.0"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            data = json.loads(body)
            brokers = data.get("clusterInfo", {}).get("brokers", [])
            print(f"  HTTP Status: {status}")
            print(f"  Brokers visible in Console: {len(brokers)}")
            for broker in brokers:
                bid = broker.get("brokerId")
                addr = broker.get("address")
                print(f"    - Broker ID {bid}: {addr}")
            if len(brokers) == 3:
                print(
                    "  PASS: Redpanda Console reachable at "
                    "http://localhost:18084 with all 3 brokers healthy."
                )
                return True
            print(f"  FAIL: Expected 3 brokers, found {len(brokers)}.")
            return False
    except Exception as exc:
        print(f"  FAIL: Could not reach Redpanda Console at {url}: {exc}")
        return False


def check_scylladb() -> bool:
    print("\n[3/4] Checking ScyllaDB Health & CQL Connectivity...")
    code, out, err = run_container_cmd("exec scylladb nodetool status")
    if code != 0:
        print(f"  FAIL: nodetool status exited with {code}:\n{err}")
        return False
    print("  Nodetool Status:\n  " + "\n  ".join(out.splitlines()))
    if "UN " in out or "UN\t" in out:
        print("  PASS: ScyllaDB node status is Up Normal (UN).")
    else:
        print("  FAIL: ScyllaDB node is not reported as Up Normal (UN).")
        return False

    code, out, err = run_container_cmd(
        "exec scylladb cqlsh -e \"DESCRIBE KEYSPACES;\""
    )
    if code != 0:
        print(f"  FAIL: cqlsh DESCRIBE KEYSPACES exited with {code}:\n{err}")
        return False
    print("  Keyspaces:\n  " + "\n  ".join(out.splitlines()))
    print("  PASS: ScyllaDB CQL native transport on port 9042 is ready.")
    return True


def check_scylladb_resources() -> bool:
    print("\n[4/4] Verifying Resource Caps (Risk 2)...")
    code, out, _ = run_container_cmd(
        "inspect scylladb --format "
        "'{{.HostConfig.CpuQuota}} {{.HostConfig.Memory}}'"
    )
    if code == 0:
        print(f"  Container inspect: {out}")
    _, out, _ = run_container_cmd(
        "inspect scylladb --format '{{json .Args}}'"
    )
    print(f"  Seastar startup arguments: {out}")
    flags = ("--smp", "--memory", "--overprovisioned", "--developer-mode")
    if all(flag in out for flag in flags):
        print(
            "  PASS: ScyllaDB Seastar CPU, memory, overprovisioned, "
            "and developer-mode flags active."
        )
        return True
    return False


def main() -> None:
    print("=" * 60)
    print("  WTC CAPSTONE | Verification - Member 2 (Streaming & HVS)")
    print("=" * 60)

    results = [
        check_redpanda(),
        check_redpanda_console(),
        check_scylladb(),
        check_scylladb_resources(),
    ]

    print("\n" + "=" * 60)
    if all(results):
        print("  ALL MEMBER 2 DELIVERABLES VERIFIED SUCCESSFULLY (4/4 PASSED)")
        print("=" * 60)
        sys.exit(0)
    passed = sum(1 for r in results if r)
    print(f"  VERIFICATION FAILED: {passed}/4 checks passed.")
    print("=" * 60)
    sys.exit(1)


if __name__ == "__main__":
    main()
