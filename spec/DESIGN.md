# Technisches Design und Verträge

## Architektur

```mermaid
flowchart TD
    S["Git, lokale Dateien, Websites"] --> P["Synchronisation und Extraktion"]
    P --> A["Parquet und Medien"]
    A --> Q["Qdrant: dicht und sparse"]
    Q --> N["JupyterLab: Suche und Verwaltung"]
    Q --> M["KB-MCP und RAG"]
    M --> W["Open WebUI"]
    W --> L["vLLM: Basis und Adapter"]
    N --> T["LoRA-Dataset und Training"]
    T --> L
    W --> O["Open Terminal"]
    W --> V["Velo-MCP-App"]
```

| Baustein | Verantwortung | Vertrag und relevante Ablage |
|---|---|---|
| Konfiguration | Gemeinsame Werte und instanzspezifische Quellen | `config/config.yaml`, `config/sources.yaml`, `config/topics.yaml`, `config/instance.py`, `config/config.py` |
| Quellen | Git, Gruppen, lokale Includes, Crawler | `lib/repositories.py`, `lib/web*.py`, `lib/websites.py`; Originale unter `kb/` |
| Verarbeitung | Dokumente, Strukturen, Code, Bilder und Spezialdaten | `lib/rag_*.py`, `notebooks/01-extract/`; Parquet unter `kb-output/rag/` |
| Index und Suche | Vektoren, Generationen, Filter, Themen | `lib/rag_core.py`, `lib/search.py`, `lib/rag_topics.py`, Qdrant |
| Betrieb und Zugang | Konfiguration, Modell, Suche, UI und Terminal | `helm/{llm,qdrant,jupyterlab,open-webui,open-terminal,velo-mcp}` |
| Wissensdienste | KB-MCP, Dateiausgabe, Bootstrap | `helm/open-webui/files/{server.py,search.py,bootstrap.py,kb_webui_files.py}` |
| ML | Dataset, Training, Evaluation, Benchmarks | `lib/lora_*.py`, `notebooks/03-lora/`, `notebooks/04-llm/` |
| Inhalte | Wiederverwendbare Commands und Agentenkompetenzen | `prompts/`, `skills/`; fachliche Beispiele als austauschbarer Lieferumfang |

## Konfiguration und Speicher

`global.root` ist standardmässig `/data`; der Namespace wird ausschliesslich zur Instanzbildung verwendet. Instanzpfade sind `<root>/<namespace>/project`, `kb`, `kb-output`, `jupyterlab`, `open-webui` und `open-terminal/workspace`. Der gemeinsame Modellcache liegt unter `<root>/vllm/huggingface/hub`. Der Checkout muss unter dem erwarteten `project` liegen; ein gesetzter `POD_NAMESPACE` muss dem Instanznamen entsprechen. Externe Quellpfade müssen auf dem vorgesehenen Node vorhanden und lesbar sein; Konsumenten erhalten sie read-only. Verzeichnissymlinks dürfen logisch erhalten bleiben, Zyklen dürfen die Verarbeitung nicht endlos laufen lassen.

Die Standardkonfiguration verwendet `qwen4`, `http://qwen4.vllm:8000/v1`, `http://qdrant:6333`, Collection `kb_chunks`, Vektornamen `dense` und `bm25`, Embedding `BAAI/bge-m3`, Sparse-Modell `Qdrant/bm25` und `http://open-webui-webui:8080`. Python verwendet standardmässig 3400 Zeichen Chunkgrösse, 320 Überlappung, Embedding-Batches von 16, Upsert-Batches von 64 und Top 6 bei Antworten; WebUI hat separat Top 12. Sämtliche Werte müssen über die bestehenden Konfigurationsstellen überschreibbar sein. Modellprofile unter `helm/llm/models/` bestimmen Modell-ID, Optionen und gegebenenfalls NodePort; `thinking` ist für unterstützte Profile als Server-Default schaltbar, Notebook-Aufrufe deaktivieren es separat, soweit unterstützt.

## Verarbeitung und Datenverträge

1. Quellenkonfiguration validieren und unter `kb/<kategorie>/` synchronisieren. Git-Gruppen bilden eine gemeinsame Kategorie mit Unterverzeichnissen. Websites erhalten je Quelle `pages/`, `documents/`, `images/` und `.crawler/manifest.json`. `include`/`exclude` betreffen Pfade; ausgeschlossene Pfade haben Vorrang. Für Webquellen sind nur im Manifest erfasste, aktuell ausgewählte Dateien Kandidaten.
2. Crawler-Defaults: Tiefe 3, höchstens 1000 Seiten und 1000 Dateien pro Lauf, 1 Sekunde Verzögerung, Sitemap aktiv, statisches HTML; die Startseite ist erlaubt. HTTP-Validatoren unterstützen 304; Downloadlimit 64 MiB. Bei erneutem 429 oder `Retry-After` über 60 Sekunden Lauf abbrechen. 404/410 entfernt lokale Dateien nicht automatisch. XML/XSD-Abhängigkeiten unter erlaubten Pfaden und demselben Host verfolgen. HTML-Skripte werden nicht ausgeführt.
3. Extraktion erzeugt getrennte Artefaktklassen `chunks`, `pdf-images`, `special`, je Quelldatei mit nachvollziehbarem relativen Pfad. Ein Datensatz umfasst mindestens Dokument- und Chunk-ID, Pfad, Titel, Dateityp, Kategorie, Bereiche, Inhalt und Embedding-Text; struktur- oder medienabhängige Felder ergänzen Herkunft, Position und Typ. Parquet, Quellhash und Verarbeitungssignatur bilden den inkrementellen Aufbereitungsstand. Text wird an natürlichen Grenzen geteilt; leere Inhalte dürfen keine sinnlosen Treffer erzeugen.
4. Codeanalyse erfasst Sprache, Symbole, Positionen und Aufrufe; strukturierte Dokumente erfassen u. a. Markdown-Überschriften, Notebook-Zellen, Shell-Kommandos, SQL, Terraform, Kubernetes-Art und Referenzen sowie XML/XSD-Namespace, Typen und Imports. Bild- und PDF-Aufbereitung erhält Legenden, Metadaten, Vorschaubilder und optional Vision-Ergebnisse; OCR und Tabellenerkennung sind optionale ressourcenintensive Teilprozesse. Fehlende Vision-/GPU-Dienste müssen sichtbar sein.
5. Indexierung verwendet benannte dichte und sparse Vektoren und Payload mit Quellen- und Strukturmetadaten. Dokumentidentität ist aus dem relativen Pfad und der Artefaktklasse stabil ableitbar; Punktidentität berücksichtigt Dokument, Generation und Chunk. Ein Austausch darf alte gültige Daten erst nach erfolgreichem Schreiben der neuen Generation entfernen. Themenzuordnungen werden aufgrund konfigurierter Quellpräfixe in Payloads abgeglichen.
6. Hybridsuche und strukturierte Abfragen akzeptieren sinnvolle Limits und Filter. Semantische und lexikalische Ergebnisse werden kombiniert; exakte Zählungen nutzen strukturierte Daten statt einer LLM-Schätzung. Antworterzeugung reicht Treffer als Kontext an den konfigurierten OpenAI-kompatiblen Endpunkt weiter. Herkunft und URL müssen bis zur Anzeige erhalten bleiben.

## Dienste und Schnittstellen

| Dienst | Schnittstelle und Verhalten |
|---|---|
| vLLM | OpenAI-kompatibel unter `/v1`, konfigurierbare Modellprofile, GPU, API-Key und Adapter; getrennt oder gemeinsam mit Instanzdiensten betreibbar. |
| Qdrant | HTTP intern standardmässig `:6333`; eigene Collection und persistenter Speicher je Instanz; optional API-Key. |
| JupyterLab | Notebook-Oberfläche; Standard NodePort 30008, Token, konfigurierbare CPU/GPU-Ressourcen; Kernel und Dateien für die Pipeline. |
| Open WebUI | Standard NodePort 30080; Login, Modellprofile, native RAG- und MCP-Integration sowie Bootstrap-Job. Die tatsächlichen Endpunkte und Profile müssen zu den installierten Releases passen. |
| KB-Dateidienst | `/kb-files/` in WebUI; nur authentifizierte KB-leseberechtigte Nutzende; nur erlaubte, indexierte reguläre Dateien und definierte Bilder/PDF-Seiten; sichere Pfadauflösung, geeigneter Content-Type und private/no-store Antwortheader. |
| KB-MCP | Streamable HTTP `/mcp`; `schema`, `find_sources`, `search`, `scroll`, `count`; Filter und begrenzte Resultate, bei Bedarf ohne vollständigen Chunk. |
| Open Terminal | Intern `:8000`; API-Key im Secret, persistenter `/home/user`, KB- und externe Quellen read-only; kein automatisch eingehängter Service-Account-Token. |
| Velo-MCP | Streamable HTTP `/mcp`, `/healthz`, Ressource `ui://velo/wagenplan.html`; `veloplaetze(datum, ab)` und App-interne `reservieren(trip, wagen, platz)`. |

WebUI-Bootstrap muss wiederholbar sein und bestehende Machine-Berechtigungen respektieren. Profile 01–04 verwenden das verfügbare Basismodell; 05–08 werden nur mit passenden Adapterkonfigurationen sinnvoll nutzbar. Prompts und verwaltete Skills werden anhand ihrer Metadaten importiert; nicht verwaltete oder geschützte bestehende Einträge dürfen nicht stillschweigend überschrieben werden.

Velo-Demodaten: Wagen 3, vorbesetzt 2 und 4; Wagen 7, vorbesetzt 1, 3, 4 und 6. Zug um :05 ist ICE nach Lugano, um :33 EC Richtung Milano Centrale via Lugano. Der Server prüft Datum, Zeit, Zug, Wagen und Platz. Eine Reservierung aktualisiert den prozesslokalen Zustand atomar im vorgesehenen Einzelprozess; Demo-Referenzen beginnen mit `DEMO-`. Nicht existente lokale Zeiten beim Wechsel zur Sommerzeit werden ausgelassen.

## Notebook-Verträge

| Bereich | Lieferumfang und Ergebnis |
|---|---|
| `00-setup` | Umgebung/Dienste prüfen; Quellen synchronisieren und Laufbericht zeigen. |
| `01-extract` | Dokumente, Code, Bilder/PDF und Spezialdaten getrennt verarbeiten und Ergebnis prüfen. |
| `02-rag` | Index und Themen abgleichen, Suche und Antworten, Qdrant- und KB-Export, Statistik, bestätigte Bereinigung, Prompt-Import. |
| `03-lora` | Dataset, Smoke-Test und Training, Evaluation, Benchmark, Autoshop-Demolauf. |
| `04-llm` | Modell-Benchmark mit definierten Endpunkten, Laststufen, Rechen- und Tool-Tests. |

Notebooks orchestrieren wiederverwendbare Bibliotheken und zeigen Parameter, Fortschritt, Fehler und Prüfergebnisse. Quellen- oder Modelldaten dürfen nicht voraussetzungslos als im Lieferumfang vorhanden gelten.

## LoRA-Vertrag

Datenläufe sind versioniert und quellenbezogen; Trainings- und Testfragen werden getrennt, Varianten und belegte Fakten dürfen die Trennung nicht unterlaufen. Die Dataset-Publikation setzt Validierung voraus. Training speichert Konfiguration, Laufstatus und Adapter; Evaluation nutzt für Basismodell und Adapter identische Fragen und dokumentiert Antworten und Messbedingungen. GPU-Speicher, Modellrechte und erreichbare Inferenz sind Voraussetzungen; keine erfundenen Erfolgs- oder Qualitätswerte ausgeben.

## Tests und Lieferreihenfolge

Zuerst Konfigurations- und Pfadverträge, danach Quellen und Extraktion, Index/Suche, Zugriff und WebUI, Verwaltung und schliesslich Training und Spezialdemo. Für jede Story gelten ihre Akzeptanzkriterien. Automatisierte Tests verwenden kleine lokale Fixtures und Mock-Endpunkte für Fehler, Wiederholungen und Isolation; Integrationsprüfungen verwenden einen isolierten Namespace und verfügbare Dienste. GPU-, Echtquellen-, Browser- und Mehrbenutzerprüfungen sind explizit als ausgeführt oder offen auszuweisen. Sicherheitsprüfungen umfassen unautorisierte Downloads, Traversal und Symlink-Ausbruch sowie nicht bestätigte Löschungen. Keine Deployment- oder Trainingsausführung ist allein durch diese Spezifikation beauftragt.
