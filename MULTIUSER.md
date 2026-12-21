# llmeng – mehrere Umgebungen auf einem DGX Spark

Diese Anleitung installiert je Namespace eine vollständige llmeng-Umgebung mit JupyterLab, Open WebUI, MCP, Qdrant und einem eigenen Qwen-Modell. Beispiele: **4 bis 6 Umgebungen mit Qwen3.5-2B** oder **2 bis 4 mit Qwen3.5-4B**. Die Anzahl ist ein Ziel für den Lasttest, keine Kapazitätsgarantie.

## Voraussetzungen

- Die Befehle im Projektverzeichnis auf dem DGX Spark ausführen. Kubernetes, Helm, Python 3 mit PyYAML, `rsync`, NVIDIA GPU Operator und GPU-Sharing sind gemäss Haupt-README eingerichtet.
- Diese Anleitung setzt einen **Single-Node-Cluster** auf diesem Spark voraus. Die Charts verwenden lokale `hostPath`-Verzeichnisse. Auf einem Multi-Node-Cluster müssen alle beteiligten Pods einschliesslich Bootstrap auf den Node mit diesen Daten festgelegt werden.
- Der GPU Operator muss für jede Umgebung **zwei GPU-Sharing-Plätze** bereitstellen: je einen für vLLM und JupyterLab. Jupyter prüft CUDA beim Start. Für sechs Umgebungen sind somit mindestens zwölf verfügbare Plätze nötig; weitere GPU-Pods benötigen zusätzliche Plätze.
- Modell- und Container-Downloads sowie Python-Pakete müssen erreichbar sein. Die NodePorts müssen frei und von den Clients erreichbar sein.
- Jede Instanz erhält einen Namespace und eigene Daten. Der Hugging-Face-Modellcache wird gemeinsam genutzt; jedes vLLM lädt das Modell trotzdem separat in den Speicher.

## 1. Modellprofile und Konfigurationen erstellen

Das folgende Skript erzeugt aus der bestehenden `config/config.yaml` zwei vollständige Konfigurationen und zwei neue Helm-Modellprofile. Vorhandene Dateien mit diesen vier Namen werden überschrieben. Die sonstigen Einstellungen aus `config/config.yaml` bleiben in den neuen Konfigurationsdateien erhalten.

```bash
python3 - <<'PY'
from pathlib import Path
import copy
import yaml

base = yaml.safe_load(Path('config/config.yaml').read_text())
for size in ('2b', '4b'):
    profile = f'qwen35-{size}'
    cfg = copy.deepcopy(base)
    cfg['global']['llm']['profile'] = profile
    cfg['global']['llm']['url'] = f'http://{profile}:8000/v1'
    Path(f'config/config-qwen-{size}.yaml').write_text(
        yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    model = {
        'model': f'Qwen/Qwen3.5-{size.upper()}',
        'servedModelName': profile,
        'args': [
            '--dtype', 'bfloat16',
            '--tensor-parallel-size', '1',
            '--gpu-memory-utilization', '0.10',
            '--max-model-len', '16384',
            '--max-num-seqs', '2',
            '--enable-auto-tool-choice', '--tool-call-parser', 'qwen3_coder',
            '--reasoning-parser', 'qwen3',
            '--default-chat-template-kwargs', '{"enable_thinking":true}',
        ],
        'resources': {'requests': {'cpu': '1', 'memory': '4Gi'}},
    }
    Path(f'helm/llm/models/{profile}.yaml').write_text(
        yaml.safe_dump(model, allow_unicode=True, sort_keys=False))
PY
```

Die Profile sind Startwerte: Thinking ist aktiviert, die maximale Kontextlänge beträgt 16’384 Tokens, und pro vLLM werden zwei Anfragen gleichzeitig verarbeitet. Reicht der GPU-Speicher für den Start oder die gewünschte Last nicht aus, `--gpu-memory-utilization` schrittweise erhöhen oder die Kontextlänge reduzieren. Mehr Speicher pro Instanz verringert die mögliche Anzahl Instanzen.

## 2. Modell und Anzahl wählen

Die Konfiguration wird für Helm **und** für den kopierten Projektcode verwendet. `cp` überschreibt dabei die bisherige `config/config.yaml`.

Für **4 bis 6 Umgebungen mit 2B**, zum Beispiel sechs:

```bash
cp config/config-qwen-2b.yaml config/config.yaml
PREFIX=qwen2
COUNT=6
WEBUI_BASE=31880
JUPYTER_BASE=31900
```

Oder für **2 bis 4 Umgebungen mit 4B**, zum Beispiel vier:

```bash
cp config/config-qwen-4b.yaml config/config.yaml
PREFIX=qwen4
COUNT=4
WEBUI_BASE=31890
JUPYTER_BASE=31910
```

Bei Bedarf `COUNT` vor der Installation reduzieren. Die Portbereiche sind pro Variante verschieden, sodass ein späterer Vergleich möglich ist, sofern die Ressourcen ausreichen. Bereits verwendete NodePorts müssen frei gemacht oder die Basiswerte geändert werden.

## 3. Umgebungen installieren

Im gleichen Terminal nach Schritt 2 ausführen. Die Schleife bricht beim ersten Fehler ab; sie kann nach dessen Behebung erneut ausgeführt werden. Vorhandene Helm-Releases werden aktualisiert und die Quelldateien erneut synchronisiert.

```bash
set -e
: "${PREFIX:?Schritt 2 ausführen}"
: "${COUNT:?Schritt 2 ausführen}"
: "${WEBUI_BASE:?Schritt 2 ausführen}"
: "${JUPYTER_BASE:?Schritt 2 ausführen}"

for instance in $(seq 1 "$COUNT"); do
    NS="${PREFIX}-${instance}"
    DATA_ROOT=$(python3 config/instance.py "$NS" data-root)
    PROJECT_ROOT=$(python3 config/instance.py "$NS" project-root)
    MODEL_PROFILE=$(python3 config/instance.py "$NS" llm-profile)
    HF_CACHE=$(python3 config/instance.py "$NS" hf-cache)
    WEBUI_PORT=$((WEBUI_BASE + instance))
    JUPYTER_PORT=$((JUPYTER_BASE + instance))

    sudo install -d -o 1000 -g 1000 \
        "$PROJECT_ROOT" "$DATA_ROOT" \
        "$DATA_ROOT"/{kb,kb-output,jupyterlab,vllm,open-webui} \
        "$DATA_ROOT"/kb-output/{qdrant,qdrant/storage,lora,images} \
        "$HF_CACHE" "$HF_CACHE/hub" \
        "$DATA_ROOT"/open-webui/{open-webui,open-webui/data,open-webui/cache}

    sudo rsync -a --checksum --chown=1000:1000 \
        --exclude='__pycache__/' \
        --exclude='.ipynb_checkpoints/' \
        notebooks lib config prompts "$PROJECT_ROOT/"

    sudo rsync -aR --checksum --chown=1000:1000 \
        helm/llm/models "$PROJECT_ROOT/"

    helm upgrade --install "$MODEL_PROFILE" ./helm/llm \
        -n "$NS" --create-namespace \
        -f config/config.yaml -f "helm/llm/models/${MODEL_PROFILE}.yaml" \
        --wait --timeout 130m

    helm upgrade --install qdrant ./helm/qdrant \
        -n "$NS" -f config/config.yaml --wait

    helm upgrade --install open-webui ./helm/open-webui \
        -n "$NS" -f config/config.yaml \
        --set "service.nodePort=$WEBUI_PORT" \
        --set-string webui.resources.requests.cpu=250m \
        --set-string mcp.resources.requests.cpu=250m \
        --wait --timeout 30m

    helm upgrade --install jupyterlab ./helm/jupyterlab \
        -n "$NS" -f config/config.yaml \
        --set "service.nodePort=$JUPYTER_PORT" \
        --set-string resources.requests.cpu=500m \
        --set-string resources.requests.memory=4Gi \
        --wait --timeout 120m

    printf '%s: Open WebUI :%s, JupyterLab :%s\n' "$NS" "$WEBUI_PORT" "$JUPYTER_PORT"
done
```

Die reduzierten CPU- und Speicher-**Requests** helfen bei der Einplanung. Sie sind keine Verbrauchslimits. Open WebUI und MCP behalten ihre bestehenden Limits; das Qdrant-Chart im mitgelieferten Projekt definiert keine Ressourcenlimits. CPU und GPU teilen sich den Systemspeicher des Spark.

## 4. Zugriff und Kontrolle

Beispiel für 2B, Instanz 1: Open WebUI unter `http://<DGX-IP>:31881`, JupyterLab unter `http://<DGX-IP>:31901`. Für die übrigen Instanzen jeweils die Instanznummer zum gewählten Basisport addieren.

```bash
NS=qwen2-1
kubectl -n "$NS" get pods,svc
kubectl -n "$NS" get secret open-webui-secret -o jsonpath='{.data.WEBUI_ADMIN_PASSWORD}' | base64 -d; echo
kubectl -n "$NS" get secret jupyterlab-secret -o jsonpath='{.data.JUPYTER_TOKEN}' | base64 -d; echo
nvidia-smi
```

Für 4B `NS=qwen4-1` setzen. Mit einer Instanz starten und Chat, Thinking, Vision und MCP prüfen; danach weitere Instanzen installieren und die gleichzeitige Last messen. LoRA-Training zusätzlich zur Inferenz verbraucht weitere GPU- und Speicherressourcen; es ist im Kapazitätsziel nicht eingerechnet. Das separate LoRA-Profil des Projekts bleibt unverändert.

Bei `Pending` zeigen `kubectl -n "$NS" describe pod <pod-name>` und `kubectl describe node <node-name>` die Einplanungsgründe und reservierten Ressourcen. Bei vLLM-Startfehlern `kubectl -n "$NS" logs deployment/<modellprofil>` prüfen. Die Begrenzung der MCP-Treffer auf fünf ist in diesem Installationsablauf nicht enthalten.
