# open-webui

Für den persistenten Terminal-Workspace siehe [README.md](../../README.md).

Installation und Konfiguration siehe [README.md](../../README.md). Die Einstellungen stehen in `values.yaml`; `helm show values ./helm/open-webui` zeigt alle Standardwerte. Für jede Installation und jedes Upgrade `-f config/config.yaml -f config/sources.yaml` übergeben (vom Projekt-Checkout aus). Die HostPath-Verzeichnisse ergeben sich aus den gemeinsamen Basispfaden und dem Release-Namespace.

## Bootstrap-Job

Der Job prüft die WebUI-Anmeldung und wartet auf die tatsächliche Qdrant-Bereitschaft (`/readyz` und die Collections-API). Qdrant bleibt im selben Namespace über die konfigurierte interne Service-URL erreichbar (standardmässig `http://qdrant:6333`). Eine fehlende oder leere Collection ist bei einer Neuinstallation zulässig. Die Host-Adresse `http://localhost:30033` für lokales JupyterLab wird im Open-WebUI-Chart auf `http://qdrant:6333` umgesetzt; externe Qdrant-URLs bleiben unverändert.

Die Provisionierungsschritte werden bis zu dreimal versucht. Der Job selbst kann nach einem Fehlschlag zweimal erneut gestartet werden, innerhalb von `bootstrap.timeoutSeconds`. Vorhandene KB-Ressourcen, Prompts und Modellprofile werden beim erneuten Lauf abgeglichen, statt erneut angelegt. Projekt-Prompts für noch nicht konfigurierte Wissensbereiche werden mit einer Warnung importiert; Notebook-Exporte prüfen die Scopes weiterhin strikt.

Ist vLLM noch nicht erreichbar (z. B. während eines Modell-Downloads), verwendet der Job das konfigurierte Modell aus `project/helm/llm/models/<global.llm.profile>.yaml`, beziehungsweise `llm.baseModel`, sofern gesetzt. Die Modellprofile werden ohne Warten auf den Modell-Download angelegt. Auch eine noch nicht erreichbare Qdrant-Collection oder ein MCP-Server blockiert die Anlage der Modellprofile nicht. Erst danach werden Embedding, Retrieval, MCP und Sichtbarkeit geprüft. Fehlgeschlagene Funktionstests sind Warnungen; Fehler beim eigentlichen Speichern der Einträge bleiben Job-Fehler. Bei einem späteren Helm-Upgrade werden die Einträge mit den tatsächlich verfügbaren Modellen abgeglichen.

Erneut ausführen und Logs prüfen:

```bash
NS=llmeng
helm upgrade --install open-webui ./helm/open-webui -n "$NS" \
    -f config/config.yaml -f config/sources.yaml --wait --timeout 45m
kubectl -n "$NS" logs -l job-name=open-webui-bootstrap --all-containers --prefix --tail=-1
```

Offline-Regressionsprüfungen vom Projekt-Checkout aus:

```bash
python3 -m unittest discover -s tests -v
```
## MCP Apps

Der Helm-Job liest `mcpServers` aus der gemeinsamen Konfiguration. Jeder zusätzliche Server benötigt eine eindeutige ID, einen Namen und eine HTTP(S)-URL. Die ID `kb` ist für den KB-Server reserviert. Für zusätzliche interne Server gilt `auth: none`. Der API-Key des KB-Servers bleibt auf `kb` beschränkt. Die Einträge enthalten keine Zugangsdaten.

Der Bootstrap aktualisiert MCP-Verbindungen anhand ihrer ID und behält die Zugriffsrechte. Neue Verbindungen sind für alle WebUI-Benutzer lesbar. Andere Verbindungen bleiben erhalten. Wird ein Server aus der Liste entfernt, entfällt die Zuordnung zu Profil 04. Einträge in Open WebUI werden nicht automatisch gelöscht.

Profil 03 nutzt KB MCP und die Machine. Profil 04 (`kb-mcp-apps`) lädt KB MCP und alle zusätzlichen Server mit nativem Function Calling, ohne Machine und eingebaute Tools. Der Bootstrap prüft die gespeicherten Einstellungen und führt die Tool-Abfragen getrennt aus. Die LoRA-IDs bleiben gleich, ihre Anzeigenamen beginnen mit 05 bis 08. Siehe [Velo-Demo](../../Velo-MCP.md).

# Workspace Skills

Das Projekt enthält 26 Skills unter `skills/<gruppe>/<name>/SKILL.md`. Der Bootstrap-Job
importiert sie beim Installieren und Aktualisieren über die Skills-API nach
Workspace → Skills. Dazu muss das Projekt mit dem Verzeichnis `skills/` unter
`<global.root>/<namespace>/project/` verfügbar sein. Neue Skills sind für alle Benutzer lesbar. Bei bestehenden
verwalteten Skills bleiben Berechtigungen und Aktivierungszustand erhalten.
Gleichnamige Skills ohne die Kennzeichnung im Inhalt werden nicht überschrieben.
Änderungen an verwalteten Skills in WebUI werden beim nächsten abweichenden
Import durch die Version im Projekt ersetzt. Entfernte Dateien löschen keine
Skills in WebUI.

Die ersten drei Modellprofile verwenden Native Function Calling, Builtin Tools
und die Skills-Kategorie. Je nach Modell und Open-WebUI-Version kann ein Skill
mit `$` ausgewählt oder automatisch geladen werden. Die LoRA-Profile werden
nicht für automatische Skills konfiguriert. Workspace-Skills sind dennoch für
berechtigte Benutzer sichtbar und können auch bei anderen Modellen manuell
ausgewählt werden. MCP-abhängige Arbeitsabläufe benötigen die MCP-Verbindung,
Datei- und Berechnungsaufgaben eine funktionierende Open-Terminal-Machine und
gegebenenfalls passende Programme und Python-Pakete.

Das Chart verwendet ein variables `main`-Image. Die installierte Open-WebUI-Version
muss die Skills-API und die Skills-Kategorie der Builtin Tools unterstützen.
Bei API-Fehlern meldet der Bootstrap-Job den Schritt als fehlgeschlagen. Nach
Behebung kann der Bootstrap über ein Helm-Upgrade erneut ausgeführt werden.

