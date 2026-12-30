#!/bin/bash
# Eigene Installationsbefehle hier eintragen. Sie laufen bei jedem Pod-Start.
# Beispiele, bei Bedarf aktivieren:
# curl -fsSL https://raw.githubusercontent.com/mc-b/lerncloud/main/services/k8stools.sh | bash -
# curl -fsSL https://raw.githubusercontent.com/mc-b/lerncloud/main/services/cloud-cli.sh | sudo bash -

set -euo pipefail

# Architektur für kubectl bestimmen
case "$(uname -m)" in
  aarch64|arm64)
    KUBECTL_ARCH=arm64
    ;;
  x86_64|amd64)
    KUBECTL_ARCH=amd64
    ;;
  *)
    KUBECTL_ARCH=""
    echo "kubectl: Architektur $(uname -m) wird nicht unterstützt; überspringe Installation." >&2
    ;;
esac

if [[ -n "$KUBECTL_ARCH" ]]; then
  KUBECTL_RELEASE="$(curl -fsSL https://dl.k8s.io/release/stable.txt)"
  KUBECTL_URL="https://dl.k8s.io/release/${KUBECTL_RELEASE}/bin/linux/${KUBECTL_ARCH}/kubectl"

  curl -fsSL "$KUBECTL_URL" -o /tmp/kubectl
  curl -fsSL "${KUBECTL_URL}.sha256" -o /tmp/kubectl.sha256

  (
    cd /tmp
    printf '%s  kubectl\n' "$(cat kubectl.sha256)" | sha256sum --check
  )

  sudo install -m 0755 /tmp/kubectl /usr/local/bin/kubectl
  rm -f /tmp/kubectl /tmp/kubectl.sha256
fi

# Helm wird auch bei einer nicht unterstützten kubectl-Architektur versucht.
curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-4 | bash -