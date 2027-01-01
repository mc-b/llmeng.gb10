# Veloplatzreservation für Open WebUI

Ein eigenständiger Helm-Release stellt einen Python-MCP-Server und einen interaktiven
Wagenplan bereit. Es gibt keine Verbindung zur SBB. Alle Daten und Reservationen
sind simuliert. Das Chart benötigt weder ein Hostverzeichnis noch eine GPU,
Datenbank, Open Terminal, MCPO oder weitere Helm-Charts.

## Installation und Updates

Für **llmeng.gb10** gelten die [integrierte Installation und der automatische Bootstrap](../../Velo-MCP.md). Die folgenden Schritte beschreiben den eigenständigen Betrieb.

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
