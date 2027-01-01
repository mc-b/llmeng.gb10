# Veloplatzreservation für Open WebUI

Ein eigenständiger Helm-Release stellt einen Python-MCP-Server und einen interaktiven
Wagenplan bereit. Es gibt keine Verbindung zur SBB. Alle Daten und Reservationen
sind simuliert. Das Chart benötigt weder ein Hostverzeichnis noch eine GPU,
Datenbank, Open Terminal, MCPO oder weitere Helm-Charts.

## Integration in llmeng.gb10

Bei einer Neuinstallation die Reihenfolge im Haupt-README verwenden. Qdrant und die Velo-Demo laufen im selben Namespace wie Open WebUI. Der Bootstrap richtet die Verbindung und den Prompt ein. Ein manueller Import von `server.json` entfällt.

### Bestehende Installation aktualisieren

Die aktualisierten Dateien in den vollständigen Checkout übernehmen. Eigene Werte in `config/config.yaml` behalten und diesen Block auf oberster Ebene ergänzen, falls er noch fehlt. Bei einer bestehenden Liste nur den Eintrag für `velo` ergänzen.

```yaml
mcpServers:
  - id: velo
    name: Velo MCP
    description: Simulierte Veloplatzreservation Zürich HB – Lugano mit interaktivem Wagenplan
    url: http://velo-mcp:8000/mcp
    auth: none
```

Auf dem Node mit dem Projekt-HostPath aus dem Checkout ausführen. Als Argument den Namespace der bestehenden Instanz verwenden.

```bash
NS=llmeng
bash scripts/upgrade-velo.sh "$NS"
kubectl -n "$NS" logs job/open-webui-bootstrap
```

Das Skript kopiert den neuen Prompt in den Projekt-HostPath, aktualisiert die Releases `velo-mcp` und `open-webui` und führt den Velo-Helm-Test aus. Die übrigen Releases bleiben bestehen. Es setzt Helm mit `--reset-then-reuse-values` voraus. Die aktuellen Projektdateien haben Vorrang vor den bisherigen Release-Werten. Open Terminal und das zugehörige Secret werden für die Profile 01–03 weiterhin benötigt.

### Funktion prüfen

1. Im Bootstrap-Log die Meldungen `MCP kb: tool discovery succeeded.` und `MCP velo: tool discovery succeeded.` prüfen. Der Server für die Demo ist nur intern und ohne Authentifizierung erreichbar. Das setzt ein vertrauenswürdiges Cluster-Netz voraus.
2. Open WebUI neu laden. Einen neuen Chat mit **04 – Base + MCP Apps** öffnen. In diesem Profil sind nur die Server `kb` und `velo` vorausgewählt. Die Machine und die eingebauten Tools sind deaktiviert.
3. `/mcp-velo` auswählen und die Frage absenden. Der erste ICE fährt morgen um 08:05, der EC um 08:33. Die App berechnet «morgen» in der Zeitzone Europe/Zurich.
4. Einen freien Veloplatz auswählen und die Simulation bestätigen. Erst dann erscheint eine Referenz mit `DEMO-`. Bei einer neuen Abfrage ist der Platz belegt.
5. Im selben Chat «Welche Quellen enthält meine Knowledge Base?» fragen und den Aufruf des KB-Servers prüfen. Als Gegenprobe bietet Profil 03 weiterhin KB MCP und Open Terminal an.

Falls die Demo nicht erreichbar ist, protokolliert der Bootstrap die fehlgeschlagene Tool-Abfrage als Warnung. Prüfen mit `helm test velo-mcp -n "$NS" --logs`. Die interaktive Anzeige benötigt eine Open-WebUI-Version mit MCP Apps und ein Modell mit nativem Tool Calling.

Zum separaten Entfernen der Demo den Eintrag `velo` aus `mcpServers` nehmen, Open WebUI über den Befehl im Haupt-README aktualisieren, den Connector und den Prompt in Open WebUI entfernen und `helm uninstall velo-mcp -n "$NS"` ausführen. Den Prompt auch aus dem Projekt und dem HostPath entfernen, damit der nächste Import ihn nicht erneut anlegt.

## Eigenständige Installation

Die folgenden Schritte gelten für eine separate Demo im Namespace `velo-demo` mit manueller WebUI-Konfiguration.

Vom Projektverzeichnis aus genügt ein Befehl. Alle Standardwerte stehen im Chart.

```bash
helm upgrade --install velo-mcp ./helm/velo-mcp -n velo-demo --create-namespace --wait --timeout 10m
```

Alternativ lässt sich das gepackte Chart direkt installieren.

```bash
helm upgrade --install velo-mcp ./velo-mcp-0.1.0.tgz -n velo-demo --create-namespace --wait --timeout 10m
```

Eine der beiden Varianten genügt. Der Release-Name ist zugleich der Service-Name.
Der Python-Container bezieht beim Start das MCP-SDK und Zeitzonendaten über pip.
Für einen abgeschotteten Cluster ein internes Python-Image mit /bin/sh und den
Paketen aus `files/requirements.txt` verwenden. Dazu `image.repository` und
`image.tag` setzen und `installDependencies=false` verwenden. Die Anwendung selbst
nutzt keine externe Datenquelle. Ein internes Image kann bei Bedarf über
`imagePullSecrets` konfiguriert werden.

## Verbindung in Open WebUI

Eine Open-WebUI-Installation mit MCP Apps und einem stabilen WEBUI_SECRET_KEY
vorausgesetzt, unter Einstellungen → Admin → Integrationen → Connectors → MCP
die Verbindung einrichten. Im selben Kubernetes-Cluster ist der Service über
den Namespace hinweg erreichbar, sofern die Netzwerkrichtlinien dies erlauben.

| Feld | Wert |
|---|---|
| Typ | MCP (Streamable HTTP) |
| URL | `http://velo-mcp.velo-demo.svc:8000/mcp` |
| Auth | None |
| Connection ID | velo |

Alternativ im Dialog die mitgelieferte Datei `examples/server.json` importieren.
Bei abweichenden Namen oder Ports liefert der folgende Befehl die zum Release
passende Datei. Die Helm-Ausgabe zeigt den genauen Befehl auch bei anderen Namen.

```bash
kubectl -n velo-demo get configmap velo-mcp-connector -o jsonpath='{.data.server\.json}' > server.json
```

Verbindung prüfen, Zugriff festlegen, speichern und im Chat unter Tools
aktivieren. Ein Modell mit nativem Tool Calling verwenden. Das Chart schreibt
keine Einstellungen in Open WebUI und benötigt keine Administrator-Zugangsdaten.
Der Service hat keine Authentifizierung und ist für ein vertrauenswürdiges
internes Testnetz vorgesehen. Die App-Sichtbarkeit eines Tools ersetzt keine
Zugriffskontrolle für andere MCP-Clients.

## Ausprobieren

> Zeige mir morgen ab 08:00 die Veloplätze von Zürich HB nach Lugano im Wagenplan.

Die App zeigt vier Abfahrten zur Auswahl, beginnend mit dem ICE um 08:05 und
dem EC um 08:33. Der ICE endet in Lugano, der EC fährt via Lugano nach Milano
Centrale weiter. Reserviert wird in beiden Fällen nur die Strecke bis Lugano.
Das fiktive Angebot gilt stündlich rund um die Uhr in der Zeitzone Europe/Zurich.
Auch vergangene Daten sind für die Simulation erlaubt.

Jeder Zug hat Wagen 3 und 7 mit jeweils sechs Velohaken. Die Ausgangsbelegung
entspricht der Demo. Bei der ersten Fahrt ist V3 in Wagen 3 vorausgewählt,
sofern frei. Zug, Wagen und Platz können ohne Serveraufruf gewechselt werden.
Erst «Reservation simulieren» ruft das Tool `reservieren` über Open WebUI auf.
Nach der Bestätigung erscheint eine Demo-Referenz. Ist der Platz inzwischen belegt,
aktualisiert sich der Plan und fordert zu einer neuen Wahl auf.

Die Daten liegen gemeinsam für alle Nutzer im RAM eines Python-Prozesses.
Ein Neustart setzt die simulierten Buchungen zurück. Der Release verwendet
eine Replik und die Strategie Recreate. Änderungen an den Dateien unter
`files/` oder an den Values lösen beim nächsten Helm-Upgrade einen Neustart aus.

## Prüfen und entfernen

```bash
helm test velo-mcp -n velo-demo --logs
kubectl -n velo-demo logs deployment/velo-mcp
```

Der Helm-Test startet einen kurzlebigen Test-Pod. Er prüft MCP-Initialisierung,
Tool-Liste, App-Ressource und Abfahrten ohne den Belegungsstand zu ändern.
Die Darstellung und Bestätigung im Chat lassen sich mit der obigen Anfrage prüfen.

Für die Entfernung den Connector in Open WebUI löschen und den Release deinstallieren.

```bash
helm uninstall velo-mcp -n velo-demo
```

## Weiterentwicklung

`files/server.py` enthält die Fahrplan- und Reservationslogik.
`files/wagenplan.html` enthält die Oberfläche und den MCP-Apps-Handshake.
Alle Dateien unter `files/` werden schreibgeschützt als ConfigMap eingebunden.
Der Ordner ist ausschliesslich für veröffentlichbaren Anwendungscode vorgesehen.

```bash
helm lint ./helm/velo-mcp
helm template velo-mcp ./helm/velo-mcp -n velo-demo
helm package ./helm/velo-mcp
```
