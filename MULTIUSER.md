# Multiuser – mehrere llmeng-Umgebungen (KI Generiert - nicht getestet!)

Das Qwen4-LLM wird einmal zentral betrieben und von allen Benutzern gemeinsam verwendet. Pro Benutzer werden **nur JupyterLab, Open WebUI und Qdrant** eingerichtet. Der interne MCP-Server gehört zum Open-WebUI-Chart.

Jeder Benutzer erhält einen eigenen Namespace, eigenen Speicherbereich, eigene Zugangsdaten und eine eigene Qdrant-Datenbank. Es werden **keine weiteren LLM-Deployments** erstellt.

## 1. Voraussetzungen und Konfiguration

- Kubernetes und Helm sind gemäss [README.md](README.md) installiert; Qwen4 läuft bereits.
- Befehle im Projektverzeichnis auf dem Rechner ausführen, auf dem JupyterLab, Open WebUI und Qdrant laufen sollen. Das Beispiel geht von einem einzelnen Kubernetes-Storage-Node aus, da die Charts HostPath-Verzeichnisse verwenden.
- Die Einstellungen aus [SECURITY.md](SECURITY.md) berücksichtigen. NodePorts im Beispiel sind für ein vertrauenswürdiges LAN/VPN vorgesehen.

In `config/config.yaml` ist das gemeinsame Modell bereits vorkonfiguriert:

```yaml
global:
  root: /data
  llm:
    profile: qwen4
    url: http://qwen4.vllm:8000/v1
  qdrant:
    url: http://qdrant:6333
  openWebUIUrl: http://open-webui-webui:8080
```

Die übrigen Werte in der Datei beibehalten. Falls Qwen4 auf einem anderen Kubernetes-Cluster betrieben wird, in `config/config.yaml` nur `global.llm.url` auf dessen tatsächlichen, abgesicherten Modell-Endpunkt ändern. Die Qdrant- und WebUI-Adressen bleiben unverändert: Kubernetes löst sie in jedem Benutzer-Namespace separat auf.

### JupyterLab mit oder ohne GPU

Standardmässig fordert das JupyterLab-Chart einen GPU-Sharing-Platz pro Benutzer an. Das separate Qwen4-Deployment verbraucht keine zusätzlichen Plätze **pro Benutzer**. Für GPU-beschleunigte Embeddings oder LoRA die bisherige JupyterLab-Konfiguration beibehalten.

Wenn die Benutzerumgebungen auf einem Rechner ohne GPU laufen sollen, vor der Installation in `helm/jupyterlab/values.yaml` die entsprechenden Abschnitte ersetzen:

```yaml
nodeSelector: {}
hostIPC: false
privileged: false
resources:
  requests:
    cpu: "1"
    memory: 4Gi
  limits:
    memory: 8Gi
```

Die bisherigen Einträge `nvidia.com/gpu` in Requests und Limits vollständig entfernen. JupyterLab unterstützt CPU-Wheels. Embeddings werden dann auf der CPU berechnet; GPU-basiertes lokales Training benötigt weiterhin eine GPU.

## 2. Anzahl Benutzer festlegen

Alle folgenden Bash-Blöcke im selben Terminal ausführen. Beispiel für vier Benutzer mit den Namespaces `llmeng-1` bis `llmeng-4`:

```bash
PREFIX=llmeng
FIRST=1
LAST=4
ROOT=/data
WEBUI_BASE=31880
JUPYTER_BASE=31900
SERVICE_TYPE=NodePort

# Vorhandene, nichtleere Schlüsseldatei des zentralen LLMs, falls es einen API-Key verlangt:
LLM_KEY_FILE=""
# LLM_KEY_FILE="$HOME/.llmeng-qwen4-api-key"

kubectl get svc -A
```

`ROOT` muss mit `global.root` in der Konfiguration übereinstimmen. Die NodePorts müssen frei sein. Für ausschliesslich internen Zugriff `SERVICE_TYPE=ClusterIP` setzen. Zum Ergänzen weiterer Benutzer nur `FIRST` und `LAST` ändern (z. B. 5 und 8).

## 3. Benutzerumgebungen installieren

Den folgenden Bash-Block vollständig ausführen. Er installiert pro Namespace genau drei Helm-Releases. Individuelle Jupyter-Tokens und WebUI-Administratorpasswörter werden bei der Erstinstallation automatisch generiert; Qdrant erhält je Benutzer einen eigenen zufälligen API-Key.

```bash
(
    set -e
    umask 077

    SEC_DIR="$HOME/.config/llmeng/multiuser"
    mkdir -p "$SEC_DIR"
    chmod 700 "$SEC_DIR"

    WEBUI_LLM_ARGS=()
    JUPYTER_LLM_ARGS=()
    if [ -n "$LLM_KEY_FILE" ]; then
        test -s "$LLM_KEY_FILE" || { echo "LLM-Key fehlt: $LLM_KEY_FILE"; exit 1; }
        WEBUI_LLM_ARGS=(--set-file "llm.apiKey=$LLM_KEY_FILE")
        JUPYTER_LLM_ARGS=(--set-file "jupyter.openAIKey=$LLM_KEY_FILE")
    fi

    for N in $(seq "$FIRST" "$LAST"); do
        NS="$PREFIX-$N"
        DATA_ROOT="$ROOT/$NS"
        PROJECT_ROOT="$DATA_ROOT/project"
        WEBUI_PORT=$((WEBUI_BASE + N))
        JUPYTER_PORT=$((JUPYTER_BASE + N))

        echo "Installiere $NS"

        # Datenverzeichnisse je Benutzer
        sudo install -d -o 1000 -g 1000 \
            "$PROJECT_ROOT" \
            "$DATA_ROOT"/{kb,kb-output,jupyterlab,open-webui} \
            "$DATA_ROOT"/kb-output/{qdrant/storage,lora,images} \
            "$DATA_ROOT"/open-webui/{open-webui/data,cache} \
            "$ROOT"/vllm/huggingface/hub

        # Projektcode kopieren; vorhandene Benutzerdateien nicht überschreiben
        sudo rsync -a --ignore-existing --chown=1000:1000 \
            --exclude='__pycache__/' \
            --exclude='.ipynb_checkpoints/' \
            notebooks lib config prompts "$PROJECT_ROOT/"

        sudo rsync -aR --ignore-existing --chown=1000:1000 \
            helm/llm/models "$PROJECT_ROOT/"

        # Separaten Qdrant-Schlüssel erzeugen und bei Wiederholung beibehalten
        QDRANT_KEY_FILE="$SEC_DIR/$NS-qdrant.key"
        if [ ! -s "$QDRANT_KEY_FILE" ]; then
            KEY=$(openssl rand -hex 32)
            printf '%s' "$KEY" > "$QDRANT_KEY_FILE"
            unset KEY
        fi
        chmod 600 "$QDRANT_KEY_FILE"

        # 1. Qdrant
        helm upgrade --install qdrant ./helm/qdrant \
            -n "$NS" --create-namespace \
            -f config/config.yaml \
            --set service.type=ClusterIP \
            --set-file "qdrant.apiKey=$QDRANT_KEY_FILE" \
            --wait --timeout 10m

        # 2. Open WebUI (inklusive MCP)
        helm upgrade --install open-webui ./helm/open-webui \
            -n "$NS" \
            -f config/config.yaml -f config/sources.yaml \
            --set "service.type=$SERVICE_TYPE" \
            --set "service.nodePort=$WEBUI_PORT" \
            --set-string admin.password='' \
            --set-string admin.secretKey='' \
            --set-file "qdrant.apiKey=$QDRANT_KEY_FILE" \
            "${WEBUI_LLM_ARGS[@]}" \
            --wait --timeout 30m

        # 3. JupyterLab
        helm upgrade --install jupyterlab ./helm/jupyterlab \
            -n "$NS" \
            -f config/config.yaml -f config/sources.yaml \
            --set "service.type=$SERVICE_TYPE" \
            --set "service.nodePort=$JUPYTER_PORT" \
            --set-string jupyter.token='' \
            --set-file "jupyter.qdrantKey=$QDRANT_KEY_FILE" \
            "${JUPYTER_LLM_ARGS[@]}" \
            --wait --timeout 120m

        printf '%s: Open WebUI :%s, JupyterLab :%s\n' \
            "$NS" "$WEBUI_PORT" "$JUPYTER_PORT"
    done
)
```

Die Modellprofile unter `helm/llm/models` werden lediglich als Konfigurationsdateien mitkopiert, damit Python und WebUI das gemeinsame Modell identifizieren können. Das LLM selbst wird weder installiert noch gestartet oder verändert.

Die Schleife stoppt beim ersten Fehler. Bei Wiederholung mit unveränderten Einstellungen bleiben vorhandene Benutzerdateien und automatisch generierte Zugangsdaten erhalten. Für bestehende Installationen mit Default-Passwort die Zugangsdaten ausdrücklich ersetzen. Mit einem Benutzer beginnen und dessen Funktion prüfen; danach weitere hinzufügen.

## 4. Zugangsdaten und URLs

Für die Standardbelegung aus Schritt 2:

| Namespace | Datenverzeichnis | Open WebUI | JupyterLab |
|---|---|---|---|
| llmeng-1 | /data/llmeng-1 | 31881 | 31901 |
| llmeng-2 | /data/llmeng-2 | 31882 | 31902 |
| llmeng-3 | /data/llmeng-3 | 31883 | 31903 |
| llmeng-4 | /data/llmeng-4 | 31884 | 31904 |

Im Browser z. B. `http://<Kubernetes-Host>:31881` und `http://<Kubernetes-Host>:31901` aufrufen. Nur im vorgesehenen privaten Netz/VPN verwenden; für andere Netze HTTPS einsetzen.

Zugangsdaten für einen bestimmten Benutzer in einem privaten Terminal anzeigen:

```bash
NS=llmeng-1

kubectl -n "$NS" get pods,svc

kubectl -n "$NS" get secret open-webui-secret \
    -o jsonpath='{.data.WEBUI_ADMIN_PASSWORD}' | base64 -d; echo

kubectl -n "$NS" get secret jupyterlab-secret \
    -o jsonpath='{.data.JUPYTER_TOKEN}' | base64 -d; echo
```

Der WebUI-Login lautet standardmässig `admin@lerncloud.local`. Wenn `SERVICE_TYPE=ClusterIP` gewählt wurde, sind die genannten NodePorts nicht aktiv; dann können die Dienste per Port-Forwarding oder entsprechend konfiguriertem HTTPS-Ingress erreicht werden.

## 5. Kontrolle

```bash
for N in $(seq "$FIRST" "$LAST"); do
    NS="$PREFIX-$N"
    helm list -n "$NS"
    kubectl -n "$NS" get pods,svc
done
```

In jedem Namespace sind die drei Releases `qdrant`, `open-webui` und `jupyterlab` vorhanden. Der gemeinsame Qwen4-Service bleibt ausserhalb der Benutzer-Namespaces bestehen. Chat über Open WebUI, Qdrant-Suche und ein Notebook in JupyterLab prüfen.

Die benötigten CPU-, RAM- und gegebenenfalls GPU-Ressourcen steigen mit der Benutzerzahl; es werden jedoch keine separaten LLM-Modellgewichte je Benutzer geladen. Die getrennten Namespaces und Datenverzeichnisse sind für vertrauenswürdige Benutzer gedacht und ersetzen insbesondere bei privilegierten GPU-Containern keine harte Mandantentrennung.

Am Ende von `MULTIUSER.md` ergänzen:

Stimmt. Abgestimmt auf die aktuelle `MULTIUSER.md` müssen dieselben Variablen (`PREFIX`, `FIRST`, `LAST`) und dieselben drei Helm-Releases wie bei der Installation verwendet werden.

## 6. Installation entfernen

Die in Schritt 2 festgelegten Benutzerumgebungen wieder entfernen:

```bash
for N in $(seq "$FIRST" "$LAST"); do
    NS="$PREFIX-$N"

    echo "Entferne $NS"

    helm uninstall jupyterlab open-webui qdrant \
        -n "$NS" --ignore-not-found

    kubectl delete ns "$NS" --ignore-not-found
done
```

Um nur einzelne Benutzer zu entfernen, vorher `FIRST` und `LAST` entsprechend setzen.

Die HostPath-Verzeichnisse, Benutzerdateien und lokal gespeicherten Qdrant-Schlüssel bleiben erhalten und können bei einer erneuten Installation wiederverwendet werden.

**Das zentrale Qwen4-Deployment im Namespace&#x20;**`vllm`**&#x20;sowie der gemeinsame Hugging-Face-Modellcache bleiben unverändert.**
