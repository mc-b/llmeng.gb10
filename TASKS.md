# Praktische Aufgaben mit llmeng

Die Aufgaben bauen teilweise aufeinander auf. Verwende für die Notebooks den Kernel **Python (llmeng)** und dokumentiere deine Ergebnisse mit konkreten Beispielen.

## Praktische Aufgabe 1 – Umgebung kennenlernen

Ein Team übernimmt eine bestehende llmeng-Umgebung und möchte wissen, ob alle benötigten Dienste für die Arbeit bereitstehen.

Öffne `00-setup/00-environment.ipynb` und prüfe Kernel, Dateipfade, Modell und Dienstverbindungen. Ordne anschliessend JupyterLab, Open WebUI, Qdrant und dem LLM ihre Aufgaben im Ablauf von der Quelle bis zur Antwort zu. Halte fest, welche Komponenten auf deinem Arbeitsplatz und welche auf einem entfernten Rechner laufen.

## Praktische Aufgabe 2 – Eigenes Wissen einbinden

Ein Team möchte die eigene Projektdokumentation und eine öffentlich zugängliche Website über eine gemeinsame Knowledge Base abfragen.

Ergänze `config/sources.yaml` um ein eigenes Git-Repository und eine geeignete Website. Synchronisiere die Quellen mit `00-setup/01-repositories.ipynb` und kontrolliere die geladenen Dateien und den Laufbericht. Bereite die benötigten Inhalte mit den passenden Notebooks unter `01-extract/` auf und indexiere sie mit `02-rag/06-index.ipynb`. Stelle anschliessend Fragen zu beiden Quellen und prüfe, ob die Treffer auf die erwarteten Dateien verweisen.

## Praktische Aufgabe 3 – Dokumente und Quellcode untersuchen

Ein Entwicklungsteam möchte sowohl seine Dokumentation als auch Infrastruktur- und Anwendungsdateien durchsuchbar machen.

Wähle aus deinen Quellen ein Dokument und eine Quellcodedatei, beispielsweise ein Terraform-Skript oder ein Jupyter-Notebook. Bereite sie mit `02-documents.ipynb` beziehungsweise `03-sourcecode.ipynb` auf und führe danach die Indexierung aus. Vergleiche die erzeugten Inhalte und Metadaten mit den Originaldateien und prüfe mit `02-rag/07-query.ipynb` eine passende Suchanfrage.

## Praktische Aufgabe 4 – Fragen und Quellen vergleichen

Eine Fachperson möchte verlässliche Antworten auf Fragen zu den eigenen Unterlagen erhalten und nachvollziehen können, woher die Aussagen stammen.

Formuliere fünf Fragen zu deiner Knowledge Base und stelle sie in Open WebUI sowie mit `02-rag/07-query.ipynb`. Untersuche die gefundenen Textstellen und öffne die angegebenen Originaldateien. Beurteile, welche Antworten durch die Quellen gestützt sind und wo Informationen fehlen oder falsch wiedergegeben werden.

## Praktische Aufgabe 5 – Prompts bereitstellen

Ein Kursteam benötigt wiederverwendbare Fragen, die sich auf einen bestimmten Themenbereich der Knowledge Base beziehen.

Erstelle fünf einzelne Markdown-Dateien im Verzeichnis `project/prompts/` nach dem Muster der vorhandenen Prompt-Dateien. Vergib eindeutige Commands und einen passenden Scope und stelle die Prompts mit `02-rag/10-prompts.ipynb` in Open WebUI bereit. Führe die Fragen dort aus und überprüfe, ob die Antworten zu den vorgesehenen Quellen passen.

## **Praktische Aufgabe 6 – Sprachmodelle auf dem GB10 vergleichen**

Ein Unternehmen möchte seine KI-Infrastruktur so betreiben, dass je nach Aufgabenstellung das geeignete Sprachmodell eingesetzt wird.

Vergleiche die auf dem GB10 bereitgestellten Modelle Qwen3.5-2B, Qwen3.6-35B-A3B, gpt-oss-20b und Nemotron-3-Nano-Omni anhand verschiedener Aufgaben:

- Einfache Fragen zur Unternehmensdokumentation
- Komplexe fachliche Fragen und Analysen
- Aufgaben mit Tool-Calling
- Multimodale Aufgaben mit Bildern, Audio oder Video

Beurteile die Antwortqualität, den Quellenbezug, die Antwortzeit, den Einfluss von Thinking und den Speicherbedarf auf dem GB10. Führe zusätzlich `04-llm/20-benchmark.ipynb` mit den entsprechenden Endpunkten aus.

Begründe anhand deiner Ergebnisse, für welche Aufgaben ein kleines Modell ausreicht, wann sich der Einsatz eines leistungsfähigeren Modells lohnt und welche Vorteile spezialisierte Modelle bieten.

**Konfiguration in Open WebUI**

1\. Öffne **Settings → Connections** und füge über **+** eine Verbindung vom Typ **OpenAI (Responses)** hinzu. Hinterlege die entsprechende URL des jeweiligen Modells auf dem GB10. Wiederhole diesen Schritt für alle benötigten Endpunkte.

2\. Wechsle zu **Workspace → Models** und verwende die folgenden bestehenden Modellkonfigurationen als Vorlage:

- **01 – Base LLM**
- **03 – Base + MCP**

3\. Klone diese Modellkonfigurationen für die zu vergleichenden Sprachmodelle. Passe jeweils den Namen und das zugrunde liegende Basismodell an. Übernimm die übrigen Einstellungen unverändert, um vergleichbare Testbedingungen sicherzustellen.

## Praktische Aufgabe 7 – Bilder für die Suche erschliessen

Eine Organisation möchte Bilder aus ihrer Dokumentation über Fragen wiederfinden und die zugehörigen Originale öffnen können.

Wähle eine Quelle mit geeigneten Bildern und bereite diese mit `01-extract/04-images.ipynb` auf. Prüfe die verfügbaren Metadaten, Legenden und Vorschauen; untersuche zusätzlich die Bildbeschreibungen, sofern ein geeignetes Vision-Modell angebunden ist. Indexiere die Ergebnisse und teste, ob eine passende Anfrage die Bilder und ihre Originaldateien findet.

## Praktische Aufgabe 8 – LoRA erproben (braucht ein Rechner mit GB10 GPU)

Ein Team möchte untersuchen, ob ein angepasstes Modell Fragen zu einem Fachgebiet besser beantwortet als das Basismodell.

Diese Aufgabe setzt die im Notebook `03-lora/12-training.ipynb` beschriebene geeignete GPU und ausreichend Speicher voraus. Erstelle aus geeigneten Prompts und dem aktuellen Index mit `11-dataset.ipynb` ein validiertes Dataset und trainiere mit `12-training.ipynb` einen Adapter. Stelle das Basismodell und die Adapter für die Evaluation bereit und vergleiche ihre Antworten mit `13-evaluation.ipynb` anhand derselben Testfragen und Quellen.
