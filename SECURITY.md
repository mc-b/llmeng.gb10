# Security – Vorbereitung der Installation

Vor der Helm-Installation gemäss [README.md](README.md) die folgenden Einstellungen vornehmen. Die Liste ist modular: Zugriff und Authentifizierung können je nach Einsatzumgebung gewählt werden. Die Beispiele beziehen sich auf eine **Neuinstallation**.

## 1. JupyterLab

Datei: `helm/jupyterlab/values.yaml`

```yaml
jupyter:
  token: ""
```

Ein leerer Token-Wert führt bei der Erstinstallation zur automatischen Generierung eines zufälligen Tokens. Alternativ einen eigenen starken Token verwenden. Den bisherigen Default-Wert `insecure` nicht verwenden.

Optional: Soll JupyterLab nur intern per Port-Forwarding oder HTTPS-Ingress erreichbar sein, zusätzlich ändern:

```yaml
service:
  type: ClusterIP
```

## 2. Open WebUI

Datei: `helm/open-webui/values.yaml`

```yaml
admin:
  email: admin@lerncloud.local
  password: ""
  secretKey: ""
```

Bei der Erstinstallation erzeugt das Chart automatisch ein zufälliges Administratorpasswort und einen Signaturschlüssel. Alternativ ein eigenes starkes Passwort verwenden.

Optional: Externen NodePort entfernen:

```yaml
service:
  type: ClusterIP
```

Die automatisch generierten Zugangsdaten nach der Installation wie in der README aus den Kubernetes-Secrets abfragen und sicher aufbewahren. Ein leerer Wert bei einem **bestehenden** Release übernimmt hingegen das vorhandene Secret – auch wenn dieses noch den alten Default enthält.

## 3. LLM absichern

Datei: `helm/llm/values.yaml`

Eine der folgenden Varianten wählen.

### A – LLM ohne NodePort (empfohlen)

Wenn JupyterLab, Open WebUI und das LLM im selben Kubernetes-Cluster laufen:

```yaml
service:
  type: ClusterIP
ingress:
  enabled: false
api:
  enabled: false
```

Das LLM ist damit nur intern erreichbar. Ein API-Key kann auch für interne Modelle gemäss Variante B zusätzlich aktiviert werden.

**Wichtig:** In den Installationsbefehlen der README die Option `--set service.type=NodePort` entfernen bzw. durch `--set service.type=ClusterIP` ersetzen. Falls ein Modellprofil unter `helm/llm/models/` den Service-Typ überschreibt, auch dort `service.type: ClusterIP` setzen. Kommandozeilenwerte und Modellprofile haben Vorrang vor den Standardwerten im Chart.

### B – LLM mit NodePort und API-Key

Wenn das LLM von einem anderen Rechner bzw. Kubernetes-Cluster erreichbar sein muss:

```yaml
service:
  type: NodePort
api:
  enabled: true
  existingSecret: qwen4-security-api
  key: api-key
```

Den Secret-Namen pro Modell wählen. Nach der Kubernetes-Grundinstallation, aber vor der Helm-Installation des Modells, einen zufälligen API-Key erzeugen und das Secret anlegen:

```bash
LLM_NS=vllm
LLM_SECRET=qwen4-security-api
LLM_KEY_FILE="$HOME/.llmeng-qwen4-api-key"
umask 077
[ -s "$LLM_KEY_FILE" ] || openssl rand -hex 32 | tr -d '\n' > "$LLM_KEY_FILE"
chmod 600 "$LLM_KEY_FILE"

kubectl get namespace "$LLM_NS" >/dev/null 2>&1 || kubectl create namespace "$LLM_NS"

kubectl apply -f - <<EOF
apiVersion: v1
kind: Secret
metadata:
  name: ${LLM_SECRET}
  namespace: ${LLM_NS}
type: Opaque
data:
  api-key: $(base64 < "$LLM_KEY_FILE" | tr -d '\n')
EOF
```

Bei mehreren Modellen Namespace, Secret-Namen und Schlüsseldatei entsprechend anpassen. Danach das LLM gemäss README installieren.

Denselben API-Key müssen auch die beiden Verbraucher erhalten:

| Datei | Konfigurationswert |
|---|---|
| `helm/open-webui/values.yaml` | `llm.apiKey` |
| `helm/jupyterlab/values.yaml` | `jupyter.openAIKey` |

Den Key nicht in versionierte YAML-Dateien schreiben. Die folgenden Optionen beim jeweiligen Helm-Installationsbefehl aus der README ergänzen:

- Open WebUI: `--set-file "llm.apiKey=$LLM_KEY_FILE"`
- JupyterLab: `--set-file "jupyter.openAIKey=$LLM_KEY_FILE"`

Die Schlüsseldatei muss auf dem Rechner, der Helm ausführt, vorhanden sein. Bei unterschiedlichen Rechnern den Key sicher übertragen. Bei einem nicht öffentlich erreichbaren Modell kann auch `service.type: ClusterIP` mit aktivem API-Key kombiniert werden.

**Netzwerk:** NodePorts ausschliesslich in einem vertrauenswürdigen, eingeschränkten LAN/VPN freigeben. Ein vLLM-API-Key schützt nicht sämtliche HTTP-Endpunkte. Über nicht vertrauenswürdige Netze HTTPS bzw. einen verschlüsselten Tunnel verwenden.

## 4. Modell- und Datenbank-URL prüfen

Datei: `config/config.yaml`

Bei internem Zugriff auf das LLM im Namespace `vllm` und auf Qdrant im eigenen Namespace:

```yaml
global:
  llm:
    url: http://qwen4.vllm:8000/v1
  qdrant:
    url: http://qdrant:6333
```

Für Variante 3B die tatsächliche, abgesicherte Modell-URL einsetzen. Modellprofil, Collection und übrige vorhandene Einstellungen beibehalten.

Die Konfiguration vor dem Kopieren der Dateien gemäss README anpassen.

## 5. Qdrant (optional)

Datei: `helm/qdrant/values.yaml`

```yaml
service:
  type: ClusterIP
```

Den Parameter `--set service.type=NodePort` im Qdrant-Installationsbefehl der README ebenfalls entfernen. Qdrant sollte nicht direkt von aussen erreichbar sein.

Optional einen eigenen Qdrant-API-Key verwenden. Dieser muss in allen drei Charts identisch sein:

| Datei | Konfigurationswert |
|---|---|
| `helm/qdrant/values.yaml` | `qdrant.apiKey` |
| `helm/open-webui/values.yaml` | `qdrant.apiKey` |
| `helm/jupyterlab/values.yaml` | `jupyter.qdrantKey` |

Einen separaten zufälligen Schlüssel erzeugen:

```bash
QDRANT_KEY_FILE="$HOME/.llmeng-qdrant-api-key"
umask 077
[ -s "$QDRANT_KEY_FILE" ] || openssl rand -hex 32 | tr -d '\n' > "$QDRANT_KEY_FILE"
chmod 600 "$QDRANT_KEY_FILE"
```

Bei der Installation folgende Helm-Optionen ergänzen:

- Qdrant und Open WebUI: `--set-file "qdrant.apiKey=$QDRANT_KEY_FILE"`
- JupyterLab: `--set-file "jupyter.qdrantKey=$QDRANT_KEY_FILE"`

## 6. Installation

Jetzt mit der Installation gemäss README fortfahren. Vorher kontrollieren:

- [ ] Kein `insecure` als Jupyter-Token oder WebUI-Administratorpasswort.
- [ ] LLM ohne NodePort oder mit aktiviertem API-Key.
- [ ] JupyterLab und Open WebUI verwenden bei aktivierter LLM-Authentifizierung denselben Key.
- [ ] In `config/config.yaml` stimmen die internen bzw. externen URLs.
- [ ] Keine unnötigen NodePort- oder Ingress-Freigaben.
- [ ] Zugangsdaten und API-Keys nicht ins Git-Repository übernehmen.

Weiterführend: [vLLM Security](https://docs.vllm.ai/en/stable/usage/security/), [Kubernetes Secrets](https://kubernetes.io/docs/concepts/security/secrets-good-practices/) und [Qdrant Security](https://qdrant.tech/documentation/security/).
