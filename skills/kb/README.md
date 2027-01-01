# KB-Skills

Diese Skills verwenden die Wissensbasis für Recherche, Auswertungen und die Erstellung von Unterlagen.

## Skills

| Skill | Aufgabe |
| --- | --- |
| [kb-research](kb-research/SKILL.md) | Recherchiert Fragen in der KB mit Quellen und gegebenenfalls MCP-Tools. |
| [kb-inventory](kb-inventory/SKILL.md) | Ermittelt vollständige Bestandslisten und Anzahlen aus der KB. |
| [kb-image-catalog](kb-image-catalog/SKILL.md) | Erstellt bebilderte Kataloge aus Bildern der KB. |
| [kb-vehicle-portrait](kb-vehicle-portrait/SKILL.md) | Erstellt belegte Fahrzeugporträts aus KB-Quellen und Bildern. |
| [kb-document-analysis](kb-document-analysis/SKILL.md) | Öffnet und analysiert Originaldokumente aus der KB. |
| [kb-table-extraction](kb-table-extraction/SKILL.md) | Extrahiert Tabellen aus KB-PDFs und Bildern und überprüft die Ergebnisse. |
| [kb-code-analysis](kb-code-analysis/SKILL.md) | Analysiert Quellcode und Aufrufbeziehungen in der KB. |
| [kb-training](kb-training/SKILL.md) | Erstellt Ausbildungsunterlagen aus belegten KB-Quellen. |
| [kb-examination](kb-examination/SKILL.md) | Erstellt Prüfungsfragen mit Musterlösungen anhand der KB. |
| [kb-data-quality](kb-data-quality/SKILL.md) | Untersucht KB-Metadaten auf fehlende Angaben und mögliche Dubletten. |

## Verwendung

Im Chat kann ein Skill mit `$` ausgewählt werden. Bei aktivierter Skills-Kategorie kann das Modell einen passenden Skill auch selbst laden. Zum Beispiel

> Erstelle ein belegtes Fahrzeugporträt aus den vorhandenen KB-Quellen.

## Voraussetzungen

Für vollständige Bestandslisten und Code-Abfragen wird die KB-MCP-Verbindung benötigt. Für Originaldateien und erzeugte Dokumente muss Open Terminal Zugriff auf die jeweiligen Dateien haben.

Die Skills werden beim Bootstrap aus dem Projekt importiert. Die einzelnen Arbeitsanweisungen stehen in den jeweiligen `SKILL.md`-Dateien.

## KB-Dateien in Open Terminal

| Pfad in Open Terminal | Inhalt | Zugriff |
| --- | --- | --- |
| `/kb-files/kb/` | Originaldateien der KB | lesend |
| `/kb-files/project/` | Vollständiges Projekt mit Unterverzeichnissen | lesend |
| `/kb-files/kb-output/` | Vollständiger KB-Output mit Unterverzeichnissen | lesend |
| `/home/user/` | Erzeugte Dateien und Arbeitsergebnisse | schreibend |

Die Parquet-Dateien liegen unter `/kb-files/kb-output/rag/`, unter anderem in
`chunks/`, `pdf-images/` und `special/`. PyArrow wird über das Open-Terminal-Chart
installiert. Die Aufbereitungsdaten können vom aktuellen Qdrant-Index abweichen.

Die Suche liefert je nach Treffer unter anderem `source_url` und `image_url`.
Diese URLs bleiben für Quellenangaben und Bildlinks unverändert. Für die
Verarbeitung wandelt das Hilfsmodul `kb_paths.py` eine URL in einen lokalen
Dateipfad um. Es dekodiert den Pfad, entfernt Query und Fragment und prüft,
ob die Datei lesbar ist. Bei PDF-URLs mit `#page=...` gibt es die Seitenzahl
gesondert zurück. Fehlende oder nicht lesbare Dateien werden als Fehler gemeldet.

Das Open-Terminal-Chart stellt das Modul unter
`/opt/open-terminal-setup/kb_paths.py` bereit. In einer Python-Zelle oder einem
Python-Skript in Open Terminal kann es so verwendet werden:

```python
import sys
sys.path.insert(0, '/opt/open-terminal-setup')
from kb_paths import resolve_kb_url

kb_url = '/kb-files/kb/bahnbilder/Dokument%201.pdf#page=3'
datei = resolve_kb_url(kb_url)
print(datei['path'])  # /kb-files/kb/bahnbilder/Dokument 1.pdf
print(datei['page'])  # 3
print(datei['url'])   # ursprüngliche URL
```

Der Beispielaufruf setzt voraus, dass die Datei vorhanden und lesbar ist. Bei
Bildern kann `?thumbnail=1` in der URL stehen. Die Prüfung verwendet den
Originalbildpfad ohne den Query-Parameter. Die Funktion akzeptiert KB-URLs
mit den oben genannten Präfixen, optional mit `http://` oder `https://` und
Hostnamen. Sie öffnet keine URL über das Netzwerk.

Alternativ kann der Pfad als JSON im Terminal ausgegeben werden:

```bash
python3 /opt/open-terminal-setup/kb_paths.py '/kb-files/kb/bahnbilder/Dokument%201.pdf#page=3'
```

Die WebUI prüft den Zugriff auf ihre Datei-URLs. Der direkte Zugriff in Open
Terminal erfolgt über dessen Mounts und Dateirechte. Die Inhalte der KB-Mounts
müssen daher für den Terminal-Benutzer lesbar sein.

Nach Änderungen am Terminal-Chart und an den Skills werden beide Charts aus dem
Projektverzeichnis aktualisiert:

```bash
NS=llmeng
helm upgrade --install open-terminal ./helm/open-terminal -n "$NS" \
    -f config/config.yaml -f config/sources.yaml --wait --timeout 20m
helm upgrade --install open-webui ./helm/open-webui -n "$NS" \
    -f config/config.yaml -f config/sources.yaml --wait --timeout 45m
```

Das Projekt mit dem Verzeichnis `skills/` muss dabei wie in der Chart-Dokumentation
beschrieben unter `<global.root>/<namespace>/project/` verfügbar sein. Der
WebUI-Bootstrap importiert die geänderten Arbeitsanweisungen.
