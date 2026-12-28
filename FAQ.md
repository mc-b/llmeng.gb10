# Häufige Fragen zu llmeng

## JupyterLab

### Wofür verwende ich JupyterLab?

JupyterLab ist die Arbeitsumgebung für die Aufbereitung von Quellen, die Indexierung und die Auswertung. Die Notebooks liegen im Verzeichnis `notebooks/` und sind nach den Arbeitsschritten gegliedert.

### Welchen Kernel verwende ich?

Wähle für die llmeng-Notebooks **Python (llmeng)**. Dieser Kernel enthält die Projektbibliotheken und läuft parallel zum Standardkernel und zu einem vorhandenen `Python (ai)`-Kernel.

### In welcher Reihenfolge führe ich die Notebooks aus?

Beginne mit `00-setup/00-environment.ipynb` und `01-repositories.ipynb`. Bereite anschliessend die benötigten Quellen mit den Notebooks unter `01-extract/` auf und indexiere sie mit `02-rag/06-index.ipynb`. Mit `07-query.ipynb` kannst du die Suche und die Antworten prüfen.

### Wo liegen meine Quelldateien und Ergebnisse?

Die synchronisierten Quellen liegen unter `kb/` der jeweiligen Instanz. Aufbereitete Chunks, Bilder, Protokolle und weitere Ergebnisse liegen unter `kb-output/`; die ausführbaren Projektdateien befinden sich unter `project/`.

### Benötige ich für JupyterLab eine GPU?

Für die Einrichtung des llmeng-Kernels und viele Arbeitsabläufe ist keine GPU erforderlich. Rechenintensive Aufbereitung kann auf einer CPU jedoch länger dauern. Für das bestehende LoRA-Training gelten zusätzliche GPU- und Speichervoraussetzungen.

### Was prüfe ich, wenn ein Notebook ein Paket oder einen Dienst nicht findet?

Prüfe zuerst, ob `Python (llmeng)` als Kernel ausgewählt ist, und starte `00-setup/00-environment.ipynb`. Kontrolliere anschliessend die URLs und Einstellungen in `config/config.yaml` sowie die Erreichbarkeit der Dienste aus der jeweiligen Umgebung.

## Open WebUI

### Wofür verwende ich Open WebUI?

In Open WebUI stellst du Fragen an die angebundenen Sprachmodelle und nutzt die aufbereitete Knowledge Base für quellenbezogene Antworten.

### Wie gelangen eigene Fragen in Open WebUI?

Lege Markdown-Dateien mit passendem Frontmatter unter `project/prompts/` oder im `prompts/`-Verzeichnis eines eingebundenen Repositories ab. Das Notebook `02-rag/10-prompts.ipynb` exportiert die Fragen und gleicht sie mit Open WebUI ab; dafür sind ein API-Schlüssel oder ein Administratorzugang erforderlich.

### Was passiert bei einer RAG-Abfrage?

Die Suche ermittelt passende Inhalte aus Qdrant und stellt sie dem Modell als Kontext zur Verfügung. Prüfe die angegebenen Quellen, insbesondere wenn eine Antwort unvollständig oder überraschend ist.

### Wie öffne ich eine gefundene Originaldatei?

Die Antwort kann einen Link auf die Originaldatei oder eine Bildvorschau enthalten. Open WebUI liefert berechtigte, in Qdrant referenzierte Dateien über `/kb-files/` aus; die Originaldateien müssen auf dem Server vorhanden sein.

### Weshalb finde ich meine neuen Inhalte nicht?

Kontrolliere, ob die Quelle in `config/sources.yaml` steht, mit Notebook `01-repositories.ipynb` synchronisiert, mit dem passenden Notebook unter `01-extract/` aufbereitet und mit `06-index.ipynb` indexiert wurde. Prüfe anschliessend die Suche mit `07-query.ipynb`.

## Qdrant

### Welche Aufgabe hat Qdrant?

Qdrant speichert die aufbereiteten Chunks als durchsuchbare Points mit Vektoren und Metadaten. Die Suche kombiniert Dense- und BM25-Vektoren und kann strukturierte Metadaten berücksichtigen.

### Was ist der Unterschied zwischen einem Chunk und einem Point?

Ein Chunk ist ein aufbereiteter Inhaltsteil. In llmeng wird jeder Chunk mit seinen Vektoren und Metadaten als ein Point in Qdrant gespeichert. Die Laufbilanz `points` in Notebook 06 zählt die in diesem Lauf neu indexierten Chunks.

### Woher kommen die Daten für den Index?

Die Extraktionsnotebooks schreiben pro Quelldatei eine Parquet-Datei unter `kb-output/rag/chunks/`. Zusätzliche PDF-Bilder und Fachdatensätze liegen unter `kb-output/rag/pdf-images/` bzw. `kb-output/rag/special/`. Notebook `02-rag/06-index.ipynb` liest alle drei Ablagen und schreibt die Points in die konfigurierte Collection.

### Was geschieht bei wiederholter Indexierung?

Die Indexierung prüft den vorhandenen Stand und überspringt unveränderte Daten, wenn die Prüfungen erfolgreich sind. Bei geänderten Dokumenten werden neue Daten geschrieben und veraltete Generationen des betreffenden Dokuments entfernt.

### Wo liegen die Originaldateien?

Qdrant speichert Suchdaten und Metadaten; die Originaldateien liegen weiterhin unter `kb/`, erzeugte Bilder und Vorschauen unter `kb-output/images/`. Für funktionierende Dateilinks müssen diese Dateien für Open WebUI erreichbar bleiben.

## LLM

### Wie wähle ich ein Modell?

Das konfigurierte Modellprofil und die API-URL stehen in `config/config.yaml`; die verfügbaren Helm-Profile liegen unter `helm/llm/models/`. Bei einer Helm-Installation müssen Profil, bereitgestellter Modellname und URL zur laufenden Modellinstanz passen.

### Kann das Sprachmodell auf einem anderen Rechner laufen?

Ja. Die Notebooks und Open WebUI können einen erreichbaren OpenAI-kompatiblen Endpunkt verwenden. Die URL und der bereitgestellte Modellname müssen zur Konfiguration passen; Kubernetes-interne Service-Namen sind ausserhalb des Clusters in der Regel nicht direkt erreichbar.

### Wie vergleiche ich Modelle?

Mit `04-llm/20-benchmark.ipynb` kannst du konfigurierte Endpunkte unter gleichen Bedingungen vergleichen. Untersuche zusätzlich die Qualität der Antworten und deren Quellen anhand identischer Fragen.

### Warum funktioniert die Bildbeschreibung nicht mit jedem Modell?

Die Vision-Aufbereitung benötigt ein Modell und einen API-Endpunkt, die Bildanfragen unterstützen. Ein reines Textmodell erfüllt diese Voraussetzung nicht.

### Wann kann ich LoRA verwenden?

Das Training in `03-lora/12-training.ipynb` benötigt ein validiertes Dataset und eine CUDA-GPU mit BF16-Unterstützung. Der bestehende Trainer ist für ein unquantisiertes Modell ausgelegt und prüft mindestens 35 GiB verfügbaren Arbeitsspeicher; eine GPU mit 4 GB Speicher reicht für diese Implementierung nicht aus.

### Wie werden Hugging-Face-Modelle zwischengespeichert?

In der beschriebenen Helm-Installation wird der gemeinsame Modellcache über `HF_HUB_CACHE` verwendet. `HF_HOME` und Laufzeitcaches bleiben dienstspezifisch; bei mehreren Nodes ist ein HostPath-Cache jeweils lokal auf dem betreffenden Node.
