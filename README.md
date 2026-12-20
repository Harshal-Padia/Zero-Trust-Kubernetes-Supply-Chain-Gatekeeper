# Zero-Trust Kubernetes Supply-Chain Gatekeeper

End-to-end container supply-chain security pipeline that scans, generates an SPDX SBOM, signs images **keylessly** with Sigstore Cosign (GitHub Actions OIDC), and enforces cryptographic admission control plus Pod Security inside Kubernetes using **Kyverno v1.20 CEL policies**.

![Terminal proof showing Kyverno blocking unsigned and privileged pods while admitting and digest-pinning signed pods](docs/proof-tests.png)

---

## Architecture

```mermaid
flowchart LR
    A[Git Push to main] --> B[GitHub Actions CI]
    B --> C[Multi-Stage Non-Root Docker Build]
    C --> D[Trivy Scan<br/>Fail on fixable HIGH/CRITICAL]
    D --> E[Push to GHCR]
    E --> F[Syft SPDX SBOM]
    F --> G[Cosign Keyless Sign & Attest<br/>Fulcio OIDC + Rekor Log]
    G --> H[Kind Cluster: prod namespace]
    H --> I{Kyverno v1.20 CEL Policies}
    I -->|Unsigned or Privileged| J[Denied at Admission]
    I -->|Valid CI Signature + Non-Root| K[Admitted & Pinned to @sha256]
```

## Security Controls Implemented

* **Hardened Multi-Stage Container (`app/Dockerfile`):** Builds Python dependencies in a throwaway `builder` stage and copies only runtime artifacts into a slim image running as non-root `UID 10001`.
* **Shift-Left Vulnerability Gate (Trivy):** Scans the locally built image in CI *before* pushing to `ghcr.io`, failing the build on fixable `HIGH` or `CRITICAL` CVEs.
* **Signed SBOM Attestation (Syft + Cosign):** Generates an SPDX JSON Software Bill of Materials and attaches it as a cryptographically signed in-toto attestation bound to the immutable `@sha256` image digest.
* **Keyless Signing (Sigstore Fulcio + Rekor):** Uses GitHub Actions `id-token: write` OIDC tokens—eliminating static long-lived signing keys in CI secrets.
* **Namespace-Scoped Kyverno v1.20 CEL Policies (`policies/`):**
  * `NamespacedImageValidatingPolicy` (`verify-cosign-keyless`): Verifies GitHub Actions OIDC identity and Rekor transparency log entries for every image entering `prod`, and automatically mutates mutable tags (`:latest`) to immutable `@sha256` digests (`mutateDigest: true`) to prevent TOCTOU tag-swapping attacks.
  * `NamespacedValidatingPolicy` (`disallow-privileged-and-root`): Enforces `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, and blocks `privileged: true` containers.

---

## Proof Tests & Results

| Test Case | Manifest | Expected Result | Actual Result |
|---|---|---|---|
| **1. Unsigned laptop push** | `k8s/deploy-unsigned.yaml` | Blocked by `verify-cosign-keyless` | Denied at admission (`no signatures found`) |
| **2. Signed image running as root/privileged** | `k8s/deploy-root-bad.yaml` | Blocked by `disallow-privileged-and-root` | Denied at admission (Pod Security CEL check) |
| **3. CI-signed non-root image (`:latest`)** | `k8s/deploy-signed.yaml` | Admitted + rewritten to `@sha256` | Running as `...:latest@sha256:a454342b...` |

---

## Quickstart (Reproduce Locally on Kind)

### Prerequisites
`docker`, `kind`, `kubectl`, `helm`, `cosign`, `trivy`, `syft`

### 1. Create a local Kind cluster and `prod` namespace
```bash
kind create cluster --name devsecops-lab
kubectl apply -f k8s/namespace.yaml
```

### 2. Install Kyverno (tuned for 8 GB RAM laptops)
```bash
helm repo add kyverno https://kyverno.github.io/kyverno/
helm repo update
helm install kyverno kyverno/kyverno \
  -n kyverno --create-namespace \
  --set admissionController.replicas=1 \
  --set backgroundController.replicas=1 \
  --set cleanupController.replicas=1 \
  --set reportsController.replicas=1
```

### 3. Apply the Kyverno v1.20 CEL policies
```bash
kubectl apply -f policies/verify-cosign-keyless.yaml
kubectl apply -f policies/disallow-privileged.yaml
```

### 4. Run the 3 proof tests
```bash
# Should FAIL (unsigned image)
kubectl apply -f k8s/deploy-unsigned.yaml

# Should FAIL (signed image, but violates Pod Security)
kubectl apply -f k8s/deploy-root-bad.yaml

# Should SUCCEED (signed + non-root) and pin to @sha256
kubectl apply -f k8s/deploy-signed.yaml
kubectl get pod -n prod -l app=signed-demo -o jsonpath='{.items[0].spec.containers[0].image}'; echo ""
```

---

## Troubleshooting & Engineering Notes

Real issues encountered and resolved during this build (GHCR token scopes, Kyverno v1.20 CEL migration, and admission webhook diagnostics) are documented in [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
