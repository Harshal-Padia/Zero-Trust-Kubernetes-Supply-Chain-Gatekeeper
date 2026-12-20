# Troubleshooting & Lessons Learned

Real issues encountered while building this project on WSL2 + Kind (8 GB RAM laptop) and how each was diagnosed and resolved.

---

### 1. `ghcr.io` Rejected Manual Image Push (`denied: denied` / HTTP `401`)
* **Symptom:** `docker push ghcr.io/harshal-padia/supply-chain-demo:unsigned` failed with `error from registry: denied`, and `docker login ghcr.io` returned `Get "https://ghcr.io/v2/": denied: denied`.
* **Root Cause:** Two separate token issues: (1) `ghcr.io` requires a **Classic** Personal Access Token (`ghp_...`) with the `write:packages` scope (Fine-grained tokens are not supported for GHCR), and (2) pasting tokens into WSL2 can introduce hidden carriage returns or spaces.
* **Diagnosis & Fix:**
  1. Isolated Docker from GitHub by testing the token directly against `https://api.github.com/user` with `curl` (returned `401` until replaced with a valid Classic PAT).
  2. Stripped hidden whitespace/CRLF characters using `tr -d '\r\n '` and piped the token via `printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u harshal-padia --password-stdin`.
  3. Made the `supply-chain-demo` GHCR package Public so Kind could pull it without managing cluster `imagePullSecrets`.

---

### 2. Kyverno v1.20 Rejected Legacy `kyverno.io/v1` `Policy` Manifests
* **Symptom:** Applying a legacy `apiVersion: kyverno.io/v1` `kind: Policy` failed with:
  `admission webhook "validate-policy.kyverno.svc" denied the request: Kyverno v1.20 removed execution of legacy kyverno.io policy types`.
* **Root Cause:** Installing the latest Kyverno chart via Helm deployed **Kyverno v1.20**, which retired legacy `Policy`/`ClusterPolicy` creation in favor of native **CEL (Common Expression Language)** policy types under `policies.kyverno.io/v1`.
* **Fix:** Migrated both policies to modern Kyverno v1.20 CEL resources:
  * Converted signature verification to `NamespacedImageValidatingPolicy` using `verifyImageSignatures(image, [attestors.cosign])` and `validationConfigurations.mutateDigest: true`.
  * Converted Pod Security checks to `NamespacedValidatingPolicy` using `has(...)` null-safe CEL expressions.
  * Updated enforcement syntax from `validationFailureAction: Audit/Enforce` to `validationActions: [Audit]` / `[Deny]`.

---

### 3. `kubectl get pods -n prod` Showed `No resources found` Immediately After `kubectl apply` in Audit Mode
* **Symptom:** Immediately after deploying `k8s/deploy-unsigned.yaml` in `Audit` mode, `kubectl get pods -n prod` and `kubectl get polr -n prod` both returned `No resources found`.
* **Root Cause:** A `Deployment` creates a `ReplicaSet`, which creates the `Pod`. During Pod creation, Kyverno's admission webhook takes a few seconds to query `ghcr.io` and Sigstore Rekor before admitting the Pod and generating the `PolicyReport`.
* **Fix:** Verified the Pod reached `1/1 Running` after the webhook completed, and confirmed `kubectl get polr -n prod` logged `FAIL: 1` across the Pod, ReplicaSet, and Deployment before flipping `validationActions` to `Deny`.
