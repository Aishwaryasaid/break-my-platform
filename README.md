# Break My Platform

![drill](https://github.com/Aishwaryasaid/break-my-platform/actions/workflows/drill.yml/badge.svg)


<img width="1063" height="274" alt="Screenshot 2026-12-27 at 6 19 21 PM" src="https://github.com/user-attachments/assets/f259dabb-7ae2-4d81-979d-85238b771d09" />

I break an app on purpose, count how many users would notice, and give it a grade from A to F.
If the grade is too low, the pull request fails.

## Results

The same three drills, run against a weak and a strong version of the same app:

| What I broke | Weak app | Strong app | What fixed it |
|---|---|---|---|
| Killed a pod | **F**, 45 of 213 requests failed, down 10.1s | **A**, 0 of 216 failed | 2 pods instead of 1 |
| Emptied a node | **F**, 46 of 213 failed, down 10.3s | **A**, 0 of 217 failed | PodDisruptionBudget |
| Shipped a release | **F**, 40 of 213 failed, down 9.0s | **A**, 0 of 217 failed | Readiness probe |

The app takes 10 seconds to start, like many real apps.

## What surprised me

**Two pods can be as bad as one.** In an early run, emptying a node got an A. I ran the same test
again and got a C. After the first run, both pods had ended up on the same node, so the second
run removed them together. The result was the same as having only one pod.

The first A was luck. So now the script puts all the pods on one node before that drill, and
the grade no longer depends on where they happen to be.

## How it works

```
check the app is healthy -> send steady traffic -> break something -> count failures -> grade
```

| Failed requests | Grade |
|---|---|
| 0 | A |
| 1 to 2 | B |
| 3 to 5 | C |
| 6 to 10 | D |
| More than 10 | F |

A and B pass. These limits are a choice: a payment app should be stricter than a blog.

## Try it

You need Docker, [kind](https://kind.sigs.k8s.io), kubectl and Python 3.

```bash
kind create cluster --name break-lab --config cluster.yaml
kubectl create namespace demo
```

The weak app, which should fail:

```bash
kubectl apply -f weak.yaml
python3 drill.py
```

The strong app, which should pass:

```bash
kubectl delete -f weak.yaml
kubectl apply -f app.yaml
python3 drill.py
```

Each run takes about 4 to 5 minutes. The script empties nodes, so it refuses to run on anything
that isn't a kind cluster.

## In GitHub Actions

Every pull request creates a fresh cluster, deploys `app.yaml` and runs the drills.
Set the `drill` check as required in the branch rules, and a change that hurts users can't be merged.

## Limits

- These are planned problems. A node that crashes without warning is different, because
  Kubernetes needs time to notice it.
- It sends about 5 requests a second from one place, so very short problems can be missed.

## Next

- A sudden node crash
- Slow network between services
