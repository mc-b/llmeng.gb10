# Open Terminal

Dieses Chart stellt Open Terminal als separaten Pod mit internem ClusterIP-Service bereit. Die Verbindung erfolgt über die Machines-Integration von Open WebUI. Der Workspace ist persistent. Projekt, KB-Quellen und KB-Output sind im Terminal schreibgeschützt eingebunden. Der Pod benötigt keine GPU und keinen Kubernetes-Service-Account-Token.

## Zugriff auf KB-Dateien

| Im Terminal | Verzeichnis auf dem Node bei `global.root: /data`, Namespace `llmeng` |
|---|---|
| `/kb-files/kb` | `/data/llmeng/kb` |
| `/kb-files/project` | `/data/llmeng/project` |
| `/kb-files/kb-output` | `/data/llmeng/kb-output` |

Damit können die aus den KB-Suchresultaten zurückgegebenen URLs wie `/kb-files/kb/bahnbilder/images/...jpg` nach URL-Dekodierung direkt als lokale Dateien geöffnet werden. URL-Query-Parameter wie `?thumbnail=1` und PDF-Seitenfragmente gehören nicht zum Dateinamen. Generierte Bilder liegen unter `/kb-files/kb-output/images`. Neue Dateien und PDFs gehören nach `/home/user`, da die KB-Mounts schreibgeschützt sind.

Parquet-Aufbereitungsdaten befinden sich unter `/kb-files/kb-output/rag/`, beispielsweise in `chunks`, `pdf-images` und `special`. Das Chart installiert PyArrow für die Auswertung. Die Inhalte dieser Dateien können vom aktuellen Qdrant-Index abweichen.

Auch `file:///`- und `include`-Quellen aus `config/sources.yaml` werden an ihrem absoluten Hostpfad schreibgeschützt eingebunden, damit die symbolischen Links in der KB funktionieren. Darum bei jedem Upgrade sowohl `config/config.yaml` als auch `config/sources.yaml` übergeben. Die Verzeichnisse müssen auf dem gewählten Node vorhanden und für UID 1000 lesbar sein; für Verzeichnisse ist auch Durchsuchberechtigung nötig. Symlinks auf nicht konfigurierte Ziele bleiben gegebenenfalls unauflösbar.

**Zugriff:** Wer diese Machine benutzen darf, kann alle für den Terminal-Benutzer lesbaren Dateien in diesen Mounts lesen, auch nicht indexierte Dateien. Die KB-Berechtigungen und die Indexprüfung der WebUI-Datei-URLs werden beim direkten Dateizugriff nicht angewendet. Die Freigabe der Machine entsprechend auf vertrauenswürdige Benutzer beschränken. Keine Credentials in den eingebundenen Verzeichnissen ablegen.

## Voraussetzungen

Auf dem Kubernetes-Node, auf dem der Pod laufen soll, das Workspace-Verzeichnis vorbereiten. Der Standardpfad verwendet `global.root` aus `config/config.yaml` und den Release-Namespace. Bei `global.root: /data` und Namespace `llmeng`:

```bash
sudo install -d -m 700 -o 1000 -g 1000 /data/llmeng/open-terminal/workspace
```

Das offizielle Image läuft als Benutzer `user` (UID 1000). Der Mount überdeckt dessen Home-Verzeichnis. Einen anderen Pfad mit `storage.hostPath` konfigurieren. Bei mehreren Nodes mit `nodeSelector` sicherstellen, dass der Pod auf dem Node mit dem Verzeichnis startet; ein HostPath ist kein zwischen Nodes geteilter Speicher. Das Verzeichnis wird nicht durch Helm gelöscht. Sichere es separat.

## Installation

Vom Projektverzeichnis aus. Den Namespace bei Bedarf anpassen. Ein bestehendes Secret nicht erneut mit diesem Befehl erstellen; bei Verlust des Keys muss auch die Verbindung in Open WebUI aktualisiert werden.

```bash
NS=llmeng
openssl rand -hex 32 | tr -d '\n' | kubectl -n "$NS" create secret generic open-terminal-secret --from-file=OPEN_TERMINAL_API_KEY=/dev/stdin
helm upgrade --install open-terminal ./helm/open-terminal -n "$NS" \
  -f config/config.yaml -f config/sources.yaml --wait --timeout 20m
helm upgrade --install open-webui ./helm/open-webui -n "$NS" \
  -f config/config.yaml -f config/sources.yaml --wait --timeout 45m
```

Der API-Key wird im bestehenden Kubernetes-Secret verwaltet. Alternativ kann ein eigenes Secret mit `auth.existingSecret` und `auth.key` angegeben werden. Wenn der Secret-Inhalt geändert wird, Pod neu starten und den neuen Key in Open WebUI hinterlegen:

```bash
kubectl -n "$NS" rollout restart deployment/open-terminal
kubectl -n "$NS" rollout status deployment/open-terminal
```

## Verbindung in Open WebUI

Als Administrator unter **Settings → Integrations → Machines** eine Open-Terminal-Verbindung anlegen:

- URL: `http://open-terminal:8000` (bei abweichendem Release-Namen den Service-Namen verwenden)
- Auth: `Bearer`
- API-Key: Inhalt des Secret-Schlüssels `OPEN_TERMINAL_API_KEY`
- Unter **Access** die gewünschten Benutzer oder Gruppen berechtigen.

Den API-Key bei Bedarf lokal anzeigen und in das Formular übernehmen:

```bash
kubectl -n "$NS" get secret open-terminal-secret -o jsonpath='{.data.OPEN_TERMINAL_API_KEY}' | base64 -d
printf '\n'
```

Im Chat die Maschine auswählen und das durch den Bootstrap angelegte Profil **08 – Base + Terminal** verwenden. Es nutzt natives Function Calling, Built-in Tools und den bestehenden KB-MCP für die Suche. Uploads können über die Verbindungseinstellung `Filesystem` im Terminal-Workspace abgelegt werden. Die UI-Bezeichnungen und die Unterstützung für Machines hängen von der verwendeten Open-WebUI-Version ab. Die bestehenden Charts verwenden `main`; für reproduzierbare Upgrades eine getestete Version von Open WebUI festlegen.

## Laufende Befehle beobachten

Bei ausgewählter Machine den Dateienbereich neben dem Chat öffnen. Darunter zeigt der Terminalbereich die Befehle der KI als separate Tabs mit ihrer laufenden Ausgabe. Im Chat öffnet das Terminal-Symbol auf einer Befehlskarte die Ausgabe der jeweiligen Sitzung; über `+` lässt sich ein eigenes Terminal öffnen. In den Machine-Einstellungen zeigt **Sessions** laufende Shells und Befehle und ermöglicht deren Abbruch. Bezeichnungen und Darstellung können je nach WebUI-Version abweichen.

## Prüfung

```bash
kubectl -n "$NS" rollout status deployment/open-terminal
kubectl -n "$NS" get pods,svc -l app.kubernetes.io/instance=open-terminal
kubectl -n "$NS" logs deployment/open-terminal --tail=100
kubectl -n "$NS" logs job/open-webui-bootstrap --tail=100
```

Im Chat nach Betriebssystem und Arbeitsverzeichnis fragen. Danach eine Datei in `/home/user` erstellen, den Pod neu starten und prüfen, ob sie noch vorhanden ist. Auch Datei-Upload sowie Terminal- und Dateibrowser testen.

Für den KB-Zugriff zunächst einen vorhandenen Bildpfad aus einem tatsächlichen KB-Suchtreffer einsetzen:

```bash
kubectl -n "$NS" exec deployment/open-terminal -- sh -c 'id; ls -ld /kb-files/kb /kb-files/kb-output/images; test -r "$1" && echo lesbar || echo nicht-lesbar' -- '/kb-files/kb/bahnbilder/images/DATEINAME.jpg'
```

Bei `nicht-lesbar` Pfad und Dateirechte auf dem Node kontrollieren. Danach das Modell bitten, ein PDF mit einem Bild aus der KB zu erstellen, und das PDF aus dem Dateienbereich öffnen. Die blosse Existenz einer PDF-Datei bestätigt noch nicht, dass die Bilder darin enthalten sind.

## Betriebsmodell

Alle Benutzer mit Zugriff auf dieselbe Machine teilen sich deren Dateien und Prozesse. Für voneinander unabhängige Benutzer eigene Deployments, Secrets und Workspace-Verzeichnisse verwenden. Das vollständige Image enthält `sudo`; der Container darf daher nicht als starke Sicherheitsgrenze gegenüber böswilligen Benutzern betrachtet werden. Kein Docker-Socket, keine Kubernetes-Credentials und keine sensiblen Host-Verzeichnisse einbinden. Der ClusterIP-Service allein ersetzt keine Netzwerkregeln; falls vorhanden, mit NetworkPolicy den Zugriff auf den Open-WebUI-Pod beschränken.

Das Chart verwendet standardmässig das gepinnte ARM64-fähige Image `0.14.0`. Image und Open WebUI sollten gemeinsam auf Kompatibilität geprüft und bewusst aktualisiert werden. `image.repository`, `image.tag`, `resources`, `nodeSelector` und `storage.hostPath` sind in `values.yaml` konfigurierbar.
