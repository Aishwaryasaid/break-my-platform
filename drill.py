"""Break the app on purpose, count how many requests fail, and give it a grade."""
import json
import os
import subprocess
import sys
import time
import urllib.request

APP = os.getenv("APP", "shop")
NAMESPACE = os.getenv("NAMESPACE", "demo")
URL = os.getenv("URL", "http://localhost:8080")
SECONDS = 45              # how long each drill sends traffic
PASSING = ("A", "B")      # anything lower fails the run, and so the pull request


def kubectl(*args):
    result = subprocess.run(["kubectl", *args], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"kubectl {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout


def user_gets_page():
    try:
        with urllib.request.urlopen(URL, timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def get_pods():
    """Name and node of every pod that isn't already shutting down."""
    pods = json.loads(kubectl("get", "pods", "-n", NAMESPACE, "-l", f"app={APP}", "-o", "json"))
    return [(p["metadata"]["name"], p["spec"].get("nodeName"))
            for p in pods["items"] if "deletionTimestamp" not in p["metadata"]]


def wait_until_healthy():
    """Start every drill from a working app: 10 good answers in a row."""
    kubectl("rollout", "status", f"deployment/{APP}", "-n", NAMESPACE, "--timeout=180s")
    good, deadline = 0, time.time() + 120
    while good < 10:
        if time.time() > deadline:
            sys.exit(f"{APP} is not answering on {URL}, so there is nothing to test.")
        good = good + 1 if user_gets_page() else 0
        time.sleep(0.2)


def put_pods_on_one_node():
    """The worst case for the node drill, so the grade never depends on luck."""
    node = get_pods()[0][1]
    nodes = json.loads(kubectl("get", "nodes", "-o", "json"))["items"]
    others = [n["metadata"]["name"] for n in nodes
              if n["metadata"]["name"] != node and not n["spec"].get("unschedulable")]
    try:
        kubectl("cordon", *others)
        kubectl("rollout", "restart", f"deployment/{APP}", "-n", NAMESPACE)
        wait_until_healthy()
    finally:
        kubectl("uncordon", *others)
    return node


def run_test(command):
    """Send steady traffic, break something after 3 seconds, keep watching."""
    results = []  # a list of (time, True or False)
    started = time.time()
    breaking = None
    while time.time() - started < SECONDS:
        if not breaking and time.time() - started > 3:
            breaking = subprocess.Popen(["kubectl", *command])
        results.append((time.time(), user_gets_page()))
        time.sleep(0.2)
    if breaking.wait(timeout=120) != 0:
        sys.exit("The drill itself failed, so there is no grade.")
    return results


def grade(failed):
    if failed == 0:
        return "A"
    if failed <= 2:
        return "B"
    if failed <= 5:
        return "C"
    if failed <= 10:
        return "D"
    return "F"


def drill(name, command):
    print(f"\n=== {name} ===")
    for pod, node in get_pods():
        print(f"{pod} is on {node}")
    results = run_test(command)
    failures = [when for when, ok in results if not ok]
    failed = len(failures)
    down_for = failures[-1] - failures[0] if failures else 0
    print(f"{failed} of {len(results)} requests failed, down for about {down_for:.1f}s. "
          f"Grade: {grade(failed)}")
    return name, f"{failed} of {len(results)}", f"{down_for:.1f}s", grade(failed)


def main():
    # This script empties nodes, so never let it touch a real cluster by accident
    context = kubectl("config", "current-context").strip()
    if not context.startswith("kind-"):
        sys.exit(f"Stopped: {context!r} is not a kind cluster.")

    scores = []
    wait_until_healthy()
    scores.append(drill("Kill a pod", ["delete", "pod", get_pods()[0][0], "-n", NAMESPACE]))

    wait_until_healthy()
    node = put_pods_on_one_node()
    try:
        scores.append(drill("Empty a node", ["drain", node, "--ignore-daemonsets"]))
    finally:
        kubectl("uncordon", node)

    wait_until_healthy()
    scores.append(drill("Ship a release",
                        ["rollout", "restart", f"deployment/{APP}", "-n", NAMESPACE]))

    table = "\n".join(["| Drill | Requests failed | Down for | Grade |", "|---|---|---|---|",
                       *("| " + " | ".join(score) + " |" for score in scores)])
    print(f"\n{table}")
    if os.getenv("GITHUB_STEP_SUMMARY"):  # shows the table on the GitHub Actions page
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(table + "\n")

    if any(score[-1] not in PASSING for score in scores):
        sys.exit("\nFAILED: at least one grade is too low.")
    print("\nPASSED")


if __name__ == "__main__":
    main()
