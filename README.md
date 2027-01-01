[![License MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/license/mit)
[![License CC BY-SA 4.0](https://img.shields.io/badge/License-CC_BY--SA_4.0-lightgrey.svg)](https://creativecommons.org/licenses/by-sa/4.0/)

# Knowledge Base – LLM Engineering

> [!WARNING]
> Die Verwendung dieser Software erfolgt auf eigene Verantwortung. Der Autor übernimmt keine Haftung für Schäden oder Kosten, die durch die Installation oder Verwendung der Software entstehen.
>
> Ab Version 3 kann Open Terminal über Open WebUI Befehle und Code direkt ausführen. Dabei können Daten und Systeme im Rahmen der verfügbaren Zugriffsrechte verändert oder gelöscht werden. 
>
> Bei der Nutzung von Cloud-Diensten können zudem unkalkulierbare Kosten entstehen.

## Funktionen

**Das eigene Wissen nutzbar machen:** Binde Git-Repositories und Webseiten ein und mache deine Projektunterlagen an einem Ort durchsuchbar.


**Dokumente schnell erschliessen:** Verwandle Inhalte aus PDFs und Office-Dateien in durchsuchbare Wissensbausteine.


**Auch im Code Antworten finden:** Durchsuche Quellcode, Jupyter-Notebooks, Shell, SQL und Terraform mit passenden strukturierten Metadaten.


**Bilder ins Wissen einbeziehen:** Erschliesse Bilder über Metadaten und Legenden und ergänze sie mit einem geeigneten Vision-Modell um Beschreibungen.


**Die passenden Stellen finden:** Kombiniere semantische Suche und Stichwortsuche, um relevante Inhalte in deiner Knowledge Base aufzuspüren.


**Antworten mit Kontext erhalten:** Stelle Fragen in Open WebUI oder den Notebooks und nutze gefundene Inhalte als Grundlage für die Antworten des Sprachmodells.


**Direkt zur Quelle gelangen:** Öffne verlinkte Originaldateien und Bildvorschauen, um Suchtreffer und Antworten selbst zu überprüfen.


**Sprachmodelle ausprobieren und vergleichen:** Teste erreichbare Modelle unter gleichen Bedingungen und finde heraus, welches zu deinen Aufgaben passt.


**Gute Fragen wiederverwenden:** Verwalte Prompts als Markdown-Dateien und stelle sie in Open WebUI oder für Trainingsdaten bereit.


**Modelle an Fachwissen anpassen:** Erstelle auf geeigneter Hardware LoRA-Adapter und vergleiche ihre Antworten mit denen des Basismodells.

## Verwendete Open Source Projekte

* **JupyterLab** bereitet Dokumente, Quellcode und Bilder auf.
* **Qdrant** indexiert die erzeugten Parquet-Dateien.
* **Open WebUI** greift über RAG und MCP auf die Knowledge Base zu und liefert Dateien über einen eigenen Webserver aus.
* **Open Terminal** stellt den Open-WebUI-Modellen einen persistenten Arbeitsbereich mit Shell und schreibgeschütztem Zugriff auf die KB-Dateien zur Verfügung.
* **LoRA** nutzt Fachfragen aus Open WebUI und RAG-Antworten für das Modelltraining.

## KB-Architektur: Datenverarbeitung, RAG und LoRA

```mermaid
flowchart TD
    A["Git-Repositories und Websites kb/"] --> B["01-extract"]
    B --> C["Parquet kb-output/rag/chunks"]
    C --> D["02-rag"]
    D --> Q["Qdrant"]
    E["Open WebUI / RAG und MCP"] -->|Abfrage| Q
    A --> E
    A --> F["Markdown-Fragen"]
    F --> G["JSON / Open WebUI"]
    G --> E
    F --> H["03-lora / Dataset"]
    Q --> H
    H --> I["LoRA-Training / Adapter"]
    I --> J["vLLM / LLM"]
    E <-->|OpenAI API| J
    E <-->|MCP App| V["Velo MCP / Wagenplan"]
    E <-->|Befehle und Ergebnisse| K["Open Terminal"]
    K -->|Dateizugriff| A
    K -->|kubectl| L["Kubernetes"]

    classDef daten fill:#fef08a,stroke:#a16207,stroke-width:2px,color:#422006
    classDef prozess fill:#2563eb,stroke:#1e3a8a,stroke-width:3px,color:#ffffff
    classDef modell fill:#7e22ce,stroke:#581c87,stroke-width:3px,color:#ffffff
    class A,C,F,G daten
    class B,D,H prozess
    class I,J model
```

Alle Helm-Releases einer Instanz laufen im selben Kubernetes-Namespace. Der Namespace legt automatisch die HostPath-Verzeichnisse fest (z. B. `/data/llmeng`). Hugging Face speichert Modelle zentral unter `<global.root>/vllm/huggingface/hub/`.

## Voraussetzungen

Benötigt werden Kubernetes, Helm, Python 3, der NVIDIA GPU Operator (mit GPU-Sharing) sowie Zugriff auf Git, Container-Registries und Python-Pakete. Basis-Einstellungen liegen in `config/config.yaml`.

**Kubernetes (k3s) mit Headlamp und GPU Operator installieren (wenn nicht vorhanden)**

    curl -sfL https://raw.githubusercontent.com/mc-b/lerncloud/main/services/k3scontrol.sh | sudo bash -
    curl -sfL https://raw.githubusercontent.com/mc-b/lerncloud/main/services/k3scontroladdons.sh | sudo bash - 
    curl -sfL https://raw.githubusercontent.com/mc-b/lerncloud/refs/heads/main/services/nvidia-gpu-operator.sh | bash -     

**Gemeinsamen Hugging-Face-Cache auf dem Ubuntu-Host nutzen**

Damit die Hugging-Face-CLI (hf) auf dem Host dieselben Modelle wie die Pods findet, auf jedem beteiligten Storage-Node einmalig `/etc/environment` mit `sudoedit /etc/environment` öffnen und wie folgt ergänzen:

    HF_HUB_CACHE=/data/vllm/huggingface/hub
    
HF CLI installieren

    curl -LsSf https://hf.co/cli/install.sh | bash  
    
LLM Cache anzeigen

    hf cache ls      
    
**Repository clonen**
    
```bash    
git clone https://github.com/mc-b/llmeng.gb10 
cd llmeng.gb10  
```

**HostPath-Verzeichnisse vorbereiten und Dateien kopieren:**

```bash
NS=llmeng
DATA_ROOT=$(python3 config/instance.py "$NS" data-root)
PROJECT_ROOT=$(python3 config/instance.py "$NS" project-root)
MODEL_PROFILE=$(python3 config/instance.py "$NS" llm-profile)
HF_CACHE=$(python3 config/instance.py "$NS" hf-cache)
VLLM_ROOT=$(python3 config/instance.py vllm data-root)
sudo install -d -o 1000 -g 1000 \
    "$VLLM_ROOT/runtime"
sudo install -d -o 1000 -g 1000 \
    "${PROJECT_ROOT:?PROJECT_ROOT is missing}/" "$DATA_ROOT" \
    "$DATA_ROOT"/{kb,kb-output,jupyterlab,runtime,open-webui} \
    "$DATA_ROOT"/kb-output/{qdrant,qdrant/storage,lora,images} \
    "$HF_CACHE" "$HF_CACHE/hub" \
    "$DATA_ROOT"/open-webui/{open-webui,open-webui/data,open-webui/cache} \
    "$DATA_ROOT"/open-terminal/workspace
    
sudo rsync -a --checksum --chown=1000:1000 \
    --exclude='__pycache__/' \
    --exclude='.ipynb_checkpoints/' \
    notebooks lib config prompts skills \
    "${PROJECT_ROOT:?PROJECT_ROOT is missing}/"

sudo rsync -aR --checksum --chown=1000:1000 \
    helm/llm/models \
    "${PROJECT_ROOT:?PROJECT_ROOT is missing}/"
```

Alle Instanzverzeichnisse müssen auf dem Ziel-Node liegen und für UID/GID `1000:1000` beschreibbar sein. Externe Datenquellen benötigen nur Leserechte.

## Installation (alles auf GB10 Rechner)

```bash
helm upgrade --install "$MODEL_PROFILE" ./helm/llm -n vllm --create-namespace --set service.type=NodePort \
    -f config/config.yaml -f "helm/llm/models/${MODEL_PROFILE}.yaml" --wait --timeout 130m 
    
helm upgrade --install qdrant ./helm/qdrant -n "$NS" -f config/config.yaml  --create-namespace --wait

helm upgrade --install velo-mcp ./helm/velo-mcp -n "$NS" -f config/config.yaml --wait --timeout 10m ||
    echo "WARNUNG: Velo-Demo nicht bereit. Die KB-Installation wird fortgesetzt." >&2

helm upgrade --install open-terminal ./helm/open-terminal -n "$NS" -f config/config.yaml -f config/sources.yaml --wait --timeout 20m

helm upgrade --install open-webui ./helm/open-webui -n "$NS" -f config/config.yaml -f config/sources.yaml --wait --timeout 30m
    
helm upgrade --install jupyterlab ./helm/jupyterlab -n "$NS" -f config/config.yaml -f config/sources.yaml --wait --timeout 120m
```

* Übergib `-f config/config.yaml` bei jedem Helm-Befehl und zusätzlich `-f config/sources.yaml` bei JupyterLab, Open Terminal und Open WebUI für die externen Read-only-Mounts.
* Externe Verzeichnisse lassen sich mit `include` und relativen Linkpfaden in bestehende Repository-Strukturen einordnen. Die Charts und Notebook 01 verwenden dieselbe `sources.yaml`; siehe [Konfiguration](CONFIGURATION.md#lokale-daten-fachquellen-und-pdf-bilder).
* `global.root` ist der Basispfad. Der Namespace wird angehängt; der Projektcode liegt darunter in `project/`.
* JupyterLab und Open WebUI nutzen standardmässig NodePorts, alle anderen Dienste ClusterIP. Modelle lassen sich bei Bedarf per `--set service.type=NodePort` freischalten.
* Ingress und API-Keys sind in den Charts konfigurierbar.

Open Terminal wird vor Open WebUI installiert. Sein Helm-Chart erzeugt den API-Key automatisch im Secret `open-terminal-credentials` und behält ihn bei Upgrades bei; `auth.apiKey` erlaubt einen eigenen Wert. Der Open-WebUI-Bootstrap liest das Secret und richtet die Machine automatisch ein. Bei abweichendem Terminal-Release-Namen müssen `terminal.url` und `terminal.secretName` in den Open-WebUI-Werten entsprechend angepasst werden. Die Profile 01–03 verwenden die Machine standardmässig und nutzen natives Function Calling; Profil 02 behält RAG, Profil 03 MCP. Änderungen der Machine-Berechtigungen bleiben bei Bootstrap-Läufen erhalten.

### Modellprofile und Velo MCP App

| Profil | Wissenszugriff | Open Terminal |
|---|---|---|
| 01 – Base LLM | Basismodell | Ja |
| 02 – Base + Qdrant (RAG) | Qdrant über RAG | Ja |
| 03 – Base + MCP | KB MCP | Ja |
| 04 – Base + MCP Apps | KB MCP und Velo MCP | Nein |
| 05–08 – LoRA | Adapter für 1, 5, 10 und 20 Epochen, sofern verfügbar | Nein |

In einem neuen Chat **04 – Base + MCP Apps** wählen, `/mcp-velo` auswählen und die Frage absenden.

> Zeige mir morgen ab 08:00 die Veloplätze von Zürich HB nach Lugano im Wagenplan.

Im Wagenplan Zug, Wagen und Veloplatz auswählen und mit «Reservation simulieren» bestätigen. Alle Daten sind fiktiv. Das Profil nutzt dieselbe vLLM-Instanz wie Profil 03. Native Tool-Aufrufe stehen zur Verfügung, die eingebauten Tools und die Machine sind deaktiviert.

Die Verbindung `velo` wird beim Bootstrap eingerichtet. Für bestehende Installationen genügt nach dem Einspielen der Änderungen `bash scripts/upgrade-velo.sh "$NS"`. Voraussetzungen, Tests und die eigenständige Installation stehen in [Velo-MCP.md](Velo-MCP.md).

### Software in Open Terminal

Zusätzliche Software wird im Chart unter `helm/open-terminal/files/` eingetragen:

- `packages.txt`: Debian-Pakete, eines pro Zeile.
- `requirements.txt`: Python-Pakete im pip-Requirements-Format, beispielsweise `huggingface_hub[cli]>=1,<2` für das Kommando `hf`.
- `npm-packages.txt`: npm-Pakete, eines pro Zeile.
- `install-extra.sh`: beliebige Installationsbefehle, beispielsweise `curl ... | bash -`. Die Datei enthält auskommentierte Beispiele für die Lerncloud-Skripte.

Leere Zeilen und Kommentarzeilen mit `#` sind erlaubt. Nach einer Änderung Open Terminal aktualisieren:

```bash
helm upgrade --install open-terminal ./helm/open-terminal -n "$NS" \
    -f config/config.yaml -f config/sources.yaml --wait --timeout 30m
```

Helm startet den Pod bei geänderten Listen neu. Die Installation erfolgt beim Start und benötigt Zugang zu den Paketquellen. Python-Pakete landen in einer eigenen persistenten Umgebung unter `/home/user/.local/open-terminal-venv`; npm-Pakete unter `/home/user/.local`. Das Entfernen eines Listeneintrags deinstalliert bereits installierte Python- oder npm-Pakete nicht automatisch. Debian-Pakete werden bei jedem neuen Container aus der Liste installiert. Bei umfangreicher Installation kann `startupProbe.failureThreshold` angepasst werden.

`install-extra.sh` wird bei jedem Pod-Start nach den Paketlisten ausgeführt. Für Skripte, die Root benötigen, kann wie im Beispiel `sudo bash -` verwendet werden. Ein fehlgeschlagener Befehl bricht den Start ab; die Ausgabe steht im Pod-Log. Bei heruntergeladenen Skripten bestimmt deren aktueller Inhalt, welche Versionen installiert werden. Das Lerncloud-Skript `k8stools.sh` verwendet unter anderem `snap`, was im Container möglicherweise nicht zur Verfügung steht; `cloud-cli.sh` benötigt Root und behandelt einige Installationsfehler selbst als Warnung. Die Skripte auf Eignung und Ergebnis im Container prüfen. Ein installiertes `kubectl` benötigt für Clusterzugriff zusätzlich eine kubeconfig und passende Rechte; der Terminal-Pod erhält standardmässig keinen Service-Account-Token.

Nach dem Upgrade können im Terminal `hf --help` und, falls aktiviert, `kubectl version --client` geprüft werden.

Der Workspace liegt unter `<global.root>/<namespace>/open-terminal/workspace` und ist im Terminal als `/home/user` beschreibbar. `<global.root>/<namespace>/kb` und `kb-output/images` sind schreibgeschützt unter `/kb-files/kb` und `/kb-files/kb-output/images` eingebunden. Die in `sources.yaml` konfigurierten externen Quellen werden ebenfalls schreibgeschützt an ihren absoluten Pfaden eingebunden, damit KB-Symlinks funktionieren. Alle Verzeichnisse müssen auf dem gewählten Node existieren und für UID 1000 lesbar sein. Bei mehreren Nodes `nodeSelector` im Terminal-Chart setzen; HostPath ist node-lokal.

Wer Zugriff auf die Machine erhält, kann alle dort für den Terminal-Benutzer lesbaren KB-Dateien lesen, auch nicht indexierte Dateien. Der direkte Terminalzugriff prüft keine einzelnen KB-Dateiberechtigungen von Open WebUI. Die Machine-Freigabe kann unter Settings → Integrations → Machines eingeschränkt werden.

Im Chat zeigen der Dateien-Tab und darunter **Sessions** die Dateien und laufenden Befehle; über das Plus in der Tab-Leiste lassen sich Dateien oder ein Terminal öffnen. UI-Funktionen hängen von der verwendeten Open-WebUI- und Open-Terminal-Version ab. Ein bestehender Chat kann eine eigene Machine-Auswahl behalten; für die Standardauswahl einen neuen Chat öffnen.

## Verteilte Installation (GB10 nur LLM, Rest z.B. auf Terra Mini PC)

### Auf dem GB10 (z.B. DGX Spark) Rechner

Als Default Model wird **nvidia/Qwen4-35B-A3B-NVFP4** ein Mixture-of-Experts-Modell mit insgesamt 35 Milliarden Parametern verwendet. Die NVFP4-Quantisierung reduziert den Speicherbedarf. Es läuft auf **NodePort 30014** mit automatischem Tool-Calling, 262'144 Tokens Kontextlänge und bis zu acht parallelen Sequenzen. Für geringeren Speicherverbrauch sind die Batch-Grösse auf 2048 Tokens und die Parallelität auf acht Sequenzen begrenzt. MTP und CUDA Graphs bleiben für den Durchsatz aktiviert, der FP8-KV-Cache bleibt bei 8 GiB. Thinking lässt sich für alle unterstützten Modellprofile in `helm/llm/values.yaml` mit `thinking: true` bzw. `false` oder über `--set thinking=true` bzw. `false` einstellen (Standard: aus). Dies gilt für Qwen3/3.5/3.6/4, Gemma 4, Nemotron 3 und Inkling 2 Mini. Inkling verwendet dafür die Reasoning-Stufe `medium` bzw. `none`. GPT-OSS bleibt unverändert, da es keine echte Aus-Stufe unterstützt. Der Helm-Wert gilt für den Server-Default im Betrieb (z. B. Open WebUI); Notebook- und Bilderkennungs-Aufrufe deaktivieren Thinking bei unterstützten Modellen weiterhin ausdrücklich.

```bash
helm upgrade --install "$MODEL_PROFILE" ./helm/llm -n vllm --create-namespace \
    -f config/config.yaml -f "helm/llm/models/${MODEL_PROFILE}.yaml" --wait --timeout 130m --set service.type=NodePort
kubectl -n vllm scale deployment "$MODEL_PROFILE" --replicas=0    
```

**Weitere Modelle**:

Die LLMs werden nach der Installation auf null Replikate skaliert, damit sie bis zur gezielten Aktivierung mit `--replicas=1` keinen GPU-Speicher belegen.

**Qwen3.5-2B** ist ein kompaktes Sprachmodell mit zwei Milliarden Parametern, das sich für einfache Aufgaben und den Betrieb mit begrenzten Ressourcen eignet. Es läuft auf **NodePort 30002** mit deaktiviertem Thinking, automatischem Tool-Calling, 16’384 Tokens Kontextlänge und bis zu zwei parallelen Anfragen.

```bash
MODEL_PROFILE=qwen35-2b
helm upgrade --install "$MODEL_PROFILE" ./helm/llm -n vllm --create-namespace \
    -f config/config.yaml -f "helm/llm/models/${MODEL_PROFILE}.yaml" --wait --timeout 130m --set service.type=NodePort
kubectl -n vllm scale deployment "$MODEL_PROFILE" --replicas=0    
```

**gpt-oss-20b** ist ein offenes Mixture-of-Experts-Modell von OpenAI mit rund 21 Milliarden Parametern, von denen pro Token etwa 3,6 Milliarden aktiv sind. Es läuft auf **NodePort 30012** mit **Thinking aktiviert**, automatischem Tool-Calling, 32’768 Tokens Kontextlänge und bis zu vier parallelen Anfragen.

```bash
MODEL_PROFILE=gptoss20b
helm upgrade --install "$MODEL_PROFILE" ./helm/llm -n vllm --create-namespace \
    -f config/config.yaml -f "helm/llm/models/${MODEL_PROFILE}.yaml" --wait --timeout 130m --set service.type=NodePort
kubectl -n vllm scale deployment "$MODEL_PROFILE" --replicas=0    
```

**Nemotron-3-Nano-Omni-30B-A3B** ist ein multimodales Mixture-of-Experts-Modell von NVIDIA mit 30 Milliarden Parametern, von denen pro Token rund 3 Milliarden aktiv sind. Es läuft auf **NodePort 30013** mit über Helm steuerbarem Thinking, automatischem Tool-Calling, 32’768 Tokens Kontextlänge und bis zu acht parallelen Anfragen.

```bash
MODEL_PROFILE=nemotron3
helm upgrade --install "$MODEL_PROFILE" ./helm/llm -n vllm --create-namespace \
    -f config/config.yaml -f "helm/llm/models/${MODEL_PROFILE}.yaml" --wait --timeout 130m --set service.type=NodePort
kubectl -n vllm scale deployment "$MODEL_PROFILE" --replicas=0    
```

Die vier Modelle eignen sich für unterschiedliche Aufgaben auf dem GB10:

- **Qwen3.5-2B** ist das kleine Modell für einfache Aufgaben und schnelle Antworten bei geringem Speicherbedarf.
- **Qwen3.6-35B-A3B-NVFP4** eignet sich für anspruchsvollere Textaufgaben und Tool-Calling. Dank seiner Mixture-of-Experts-Architektur und Quantisierung bleibt es auf dem GB10 betreibbar.
- **gpt-oss-20b** eignet sich für komplexere Aufgaben, bei denen das Modell vor der Antwort nachdenken soll, beispielsweise beim Programmieren oder Analysieren.
- **Nemotron-3-Nano-Omni-30B-A3B** ergänzt die Textmodelle um die Verarbeitung von Bildern, Audio und Video und eignet sich damit für multimodale Aufgaben.
    
### Auf beliebigen Rechner mit Kubernetes 

Jupyter-Lab Installation mit llmeng-Erweiterungen ausführen. Mittels `LLM_URL` wird die Verbindung zum Base-Model (von oben) eingerichtet.

Als User `ubuntu`: 

    curl -sfL https://raw.githubusercontent.com/mc-b/lerncloud/main/services/jupyter-lab.sh | LLM_URL=http://<URL + Port von oben>/v1 bash -

## Zugriffsinformationen

| Dienst | Zugriff |
|---|---|
| Open WebUI | `http://cluster.example:30080` |
| JupyterLab | `http://cluster.example:30008` |
| Qdrant | `http://qdrant:6333` (intern), (extern: NodePort 30033) |
| Qwen3.6 | `http://qwen4:8000/v1` (intern), (extern: NodePort 30016) |
| KB MCP | `http://open-webui-mcp:8000/mcp` (intern) |
| Velo MCP App | `http://velo-mcp:8000/mcp` (intern, Simulation) |
| Open Terminal | `http://open-terminal:8000` (intern) |

**Status und Zugangsdaten abfragen:**

```bash
kubectl -n "$NS" get pods,svc

kubectl -n "$NS" get secret open-webui-secret -o jsonpath='{.data.WEBUI_ADMIN_PASSWORD}' | base64 -d; echo
kubectl -n "$NS" get secret jupyterlab-secret -o jsonpath='{.data.JUPYTER_TOKEN}' | base64 -d; echo
```

* **Open WebUI:** Login mit `admin@lerncloud.local`. Dateiausgabe läuft über `/kb-files/`.
* **JupyterLab:** Login mit dem Token. Dateiausgabe läuft über `/files/`. Es dient mit Schreibzugriff auf die Host-Daten als Engineering-Umgebung.

## Datenstruktur und Konfiguration

```text
${DATA_ROOT}/                  Instanz (Host und JupyterLab)
  project/                    Projekt-Checkout
    prompts/                  Zusätzliche Fragen für Open WebUI
    qdrant-*.tgz              Qdrant-Transferarchive aus Notebook 08
  kb/<repository>/            Git-Repositories, Originaldateien
  kb-output/
    rag/chunks/                Standard-Parquet pro Originaldatei
    rag/pdf-images/            zusätzliche PDF-Bilddatensätze
    rag/special/               zusätzliche Fachdatensätze
    qdrant/storage/            Qdrant-Datenbank
    qdrant/state/              Indexierungsstatus
    images/                    Extrahierte Bilder, Vorschauen und Cache
    tables/                    Erkannte Tabellen
    prompts/                   Open-WebUI-JSON
    lora/datasets/             Datasets
    lora/adapters/             Adapter
    lora/evaluation/           Auswertung
    lora/benchmarks/           Benchmark
  vllm/runtime/<release>/      Modell-Laufzeitcache
  jupyterlab/                  Persistentes Jupyter-Home
  open-webui/<release>/data/   Open-WebUI-Datenbank
  open-webui/<release>/cache/  MCP-Cache
  open-terminal/workspace/     Persistenter Terminal-Workspace

<global.root>/vllm/huggingface/hub/   Gemeinsamer Hugging-Face-Modellcache
```

* **Caches:** vLLM, JupyterLab und der MCP-Server teilen sich `HF_HUB_CACHE` (auch als `SENTENCE_TRANSFORMERS_HOME`). `HF_HOME` sowie Laufzeitcaches (CUDA, Triton, FastEmbed) bleiben getrennt. Der Open-WebUI-Hauptcontainer nutzt seinen eigenen Cache. Bei Multi-Node-Setups ist der HostPath-Cache pro Node lokal.
* **Konfiguration:** 
  * `config/config.yaml`: Basispfad, Service-URLs, Qdrant-Collection, Vektornamen und Embedding-Modelle.
  * `config/config.py`: Liest die YAML-Werte und ergänzt Python-/RAG-Settings.
  * `config/lora_config.py`: Trainingseinstellungen (Scopes und Pfade kommen aus `config.py`).
  * `config/sources.yaml`: Zentrale Pflege aller Repositories und RAG-Kategorien.
  * `config/topics.yaml`: Virtuelle Themenbereiche über mehrere Quellen; Kontrolle in Notebook 05, Payload-Abgleich in Notebook 06 (siehe [Konfiguration](CONFIGURATION.md#virtuelle-themenbereiche-topics)).
  * Helm-Modellprofile: Modell-ID und Inferenzparameter.

Die Notebooks 02, 03, 04 und 06 melden den Fortschritt nach jeweils 10 geprüften Dateien (`LOG_EVERY`) und beim Abschluss. Der Zeitstempel ist wie im JSONL-Protokoll in UTC. Bei der Extraktion zählt `chunks` die in diesem Lauf geschriebenen Chunks. Wiederverwendete Dateien erhöhen nur `scanned` und `skipped`.

### Export, Import und Bestandskontrolle (08, 08b, 08c)

* [08 · Qdrant Export/Import](notebooks/02-rag/08-management.ipynb): Überträgt Qdrant-Daten als TGZ, ohne gleichzeitige Verbindung zu zwei Instanzen. Mit `SCOPE = ["topics/m300", "tbz-it", "ech"]` werden mehrere Scopes als eine Vereinigung exportiert. Der Import ersetzt die vorhandenen Punkte dieser Scopes vollständig; die übrigen Punkte bleiben unverändert. `SCOPE = None` exportiert alle Collections als Snapshots und ersetzt beim Import die gleichnamigen Collections. Die lokale Qdrant-Verbindung stammt aus der Instanzkonfiguration.
* [08b · KB-Dateien exportieren](notebooks/02-rag/08b-kb-export.ipynb): Originaldateien und lokale Aufbereitung separat als TGZ mit derselben Scope-Auflösung exportieren. Hier bedeutet `None` alle konfigurierten KB-Quellen.
* [08c · KB-Aufbereitungsstatistik](notebooks/02-rag/08c-statistics.ipynb): Logtotale je Extraktionsphase, Bestandsvergleich Quellen/Parquet/Qdrant nach Verarbeitung und Dateiendung mit Totalen sowie Topic-Soll/Ist inklusive fehlender und falscher Zuordnungen.

Während Transfer oder Bestandskontrolle keine parallele Indexierung, Topic-Synchronisation oder Cleanup ausführen. Auf der Zielinstanz müssen Quellen- und Topic-Konfiguration zum Scope-Archiv passen. Vor dem Import die Vorschau kontrollieren und den destruktiven Austausch bestätigen. Ein Transfer ist nicht transaktional; nach einem Abbruch kann derselbe Import erneut gestartet werden. Keine Embeddings werden neu berechnet.

### Dateilinks und Zugriff aus Open WebUI

Pfade in Parquet und Qdrant bleiben neutral; die konkreten URLs entstehen erst bei der Ausgabe:

| Gespeicherter Pfad | JupyterLab | Open WebUI (RAG und MCP) |
|---|---|---|
| `bahnonline/Rollmaterial.pdf`, Seite 7 | `/files/kb/bahnonline/Rollmaterial.pdf#page=7` | `/kb-files/kb/bahnonline/Rollmaterial.pdf#page=7` |
| `bahnonline/RhB.jpg` | `/files/kb/bahnonline/RhB.jpg` | `/kb-files/kb/bahnonline/RhB.jpg` |
| `out/images/RhB.png` | `/files/kb-output/images/RhB.png` | `/kb-files/kb-output/images/RhB.png` |

Bei JPG- und JPEG-Treffern lädt Open WebUI die Vorschau über die Adresse des Originals mit `?thumbnail=1`. Der Server liest `thumbnail_path` aus demselben Qdrant-Treffer. Fehlt die Vorschau oder ist sie beschädigt, erzeugt er sie im Arbeitsspeicher aus dem Original mit maximal 480 Pixeln Kantenlänge. Ein Klick öffnet die Originaldatei. Die Änderung erfordert keine Neuindexierung.

* **URL-Generierung:** RAG und MCP nutzen `kb_file_links.py`. Der Adapter `kb_rag_links.py` ergänzt bei RAG-Abfragen die nötigen URL- und Markdown-Felder für das LLM.
* **Sicherheit & Auslieferung:** `/kb-files/` ist direkt in Open WebUI integriert und prüft Login sowie Leserechte. Es werden nur Dateien ausgeliefert, die exakt in der Qdrant-Collection referenziert sind. `kb/` und `kb-output/images/` sind schreibgeschützt gemountet. PDFs, Rasterbilder und Textdateien werden inline angezeigt (inkl. Byte-Range-Support), andere Formate wie HTML oder SVG als Download. JupyterLab und Open WebUI behalten getrennte Sitzungen.


## Installation entfernen

Umgebung

```bash
NS=llmeng
helm list -n "$NS"
helm uninstall jupyterlab open-webui open-terminal velo-mcp qdrant -n "$NS"
kubectl delete ns "$NS"
```

LLM Model

```bash
helm list -n vllm
helm uninstall qwen4 -n vllm
kubectl delete ns vllm
```

- - -

## Entwicklung und Einsatz künstlicher Intelligenz

Dieses Projekt wurde in Zusammenarbeit mit generativer künstlicher Intelligenz entwickelt.

Die fachliche Konzeption, Anforderungsdefinition, Architekturentscheidungen, Qualitätssicherung und Projektverantwortung liegen bei mc-b.

Wesentliche Teile des Programmcodes, der Konfigurationen, der Dokumentation und der Jupyter Notebooks wurden unter Verwendung von ChatGPT (OpenAI) generiert und im Rahmen der Projektentwicklung überprüft und weiterentwickelt.

## Lizenz

Copyright © 2026 Marcel (mc-b) Bernet, Schweiz, soweit urheberrechtlich geschützt.

* Software und Programmcode – [MIT](https://raw.githubusercontent.com/spdx/license-list-data/main/text/MIT.txt)
* Dokumentation und Schulungsunterlagen – [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
* Inhalte Dritter – [THIRD_PARTY.md](THIRD_PARTY.md)

Weitere Informationen siehe [LICENSE](LICENSE).
