# Drittanbieter und externe Inhalte

Dieses Verzeichnis beschreibt externe Quellen und Abhängigkeiten von `llmeng.gb10`.
Die in [LICENSE](LICENSE) beschriebene Zuordnung von MIT und CC BY-SA 4.0 gilt
für die eigenen Projektbeiträge. Für fremde Bestandteile gelten die jeweiligen
Lizenzbedingungen und Rechtehinweise der Rechteinhaber.

## Im Repository enthaltene Fremdbestandteile

Für den vorliegenden Projektstand liegt keine vollständige Prüfung aller Dateien
auf übernommene Inhalte vor. Diese Übersicht ist kein vollständiger Lizenznachweis.

Wer fremden Code, Bilder, Diagramme oder Texte direkt ins Repository übernimmt,
dokumentiert beim jeweiligen Bestandteil den Urheber, den Originaltitel, die Quelle,
die Lizenz oder Erlaubnis und allfällige Änderungen. Das gilt auch für Inhalte in
Notebook-Zellen und gespeicherten Ausgaben. Erforderliche Lizenztexte, Copyright-
und NOTICE-Hinweise werden mit dem jeweiligen Bestandteil weitergegeben.

## Externe Quellen der Knowledge Base

[config/sources.yaml](config/sources.yaml) legt fest, welche Quellen die Pipeline abruft.
Die Aufnahme einer URL oder eines Git-Repositories in die Konfiguration ist keine
Lizenz zur Weitergabe der abgerufenen Inhalte.

| Quelle | Inhalt | Wo die Rechteangaben zu finden sind |
|---|---|---|
| Git-Repositories und Gruppen | Quellcode, Notebooks, Lehrmaterialien und Daten | Lizenzdateien, README und Dateiköpfe des jeweiligen Commits |
| [Verein eCH](https://www.ech.ch/de) | Standards, Beilagen, XML und XSD | Hinweise in der jeweiligen Dokumentversion und in den einzelnen Schemadateien |
| [Haribu](https://www.haribu.ch/) | Fahrzeuglisten, Dokumente und Fotografien | Angaben auf der jeweiligen Detailseite und im Dokument |
| [Bahnbilder.ch – Rhätische Bahn](https://bahnbilder.ch/browse/ch/7) | Eisenbahnfotografien und Bildlegenden | Fotograf und Lizenzlink auf der jeweiligen Fotoseite |

Bei Fotos sind die Angaben für die einzelne Aufnahme massgebend. Der Crawler
speichert, soweit vorhanden, die Bild-URL (`document_url`), die Detailseite
(`photo_page`), den Fotografen (`author`) und den Lizenzlink (`license_url`).
Ein fehlender Lizenzlink bedeutet, dass die Lizenz noch zu klären ist.

Für die Veröffentlichung von Auszügen, Bildern, Parquet-Dateien oder Datensätzen
sowie für das Modelltraining sind die jeweiligen Nutzungsrechte gesondert zu
prüfen. Die Quellenangaben sollen bei der Verarbeitung erhalten bleiben.
Der LoRA-Loader in [lib/lora_config.py](lib/lora_config.py) nimmt Bahnbilder.ch
von der automatischen Auswahl der Trainingsquellen aus.

## Software und Container

Die folgenden Dateien dokumentieren, welche Software beim Aufbau der Umgebung
installiert oder als Container verwendet wird.

| Komponente | Konfiguration im Projekt |
|---|---|
| JupyterLab und Python-Pakete | [Python-Abhängigkeiten](helm/jupyterlab/files/requirements.txt) und [Systempakete](helm/jupyterlab/files/packages.txt) |
| JupyterLab-Container | [Helm-Konfiguration](helm/jupyterlab/values.yaml) |
| vLLM | [Helm-Konfiguration](helm/llm/values.yaml) |
| Qdrant | [Helm-Konfiguration](helm/qdrant/values.yaml) |
| Open WebUI | [Helm-Konfiguration](helm/open-webui/values.yaml) |

Die Paketlisten enthalten teilweise Versionsbereiche. Bei einer Weitergabe
fertiger Container oder Softwarepakete sind die tatsächlich enthaltenen Versionen
einschliesslich indirekter Abhängigkeiten und ihrer Lizenzhinweise massgebend.

## KI-Modelle und Embeddings

Die Auswahl ergibt sich aus [config/config.yaml](config/config.yaml) und den
[Modellprofilen](helm/llm/models/). Für die Modellgewichte gelten die Bedingungen
der jeweiligen Modellversion. Beispiele aus der mitgelieferten Konfiguration sind

- [NVIDIA Qwen3.6-35B-A3B-NVFP4](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4)
- [BAAI bge-m3](https://huggingface.co/BAAI/bge-m3)
- [Qdrant bm25](https://huggingface.co/Qdrant/bm25)

Bei der Weitergabe von Modellgewichten oder LoRA-Adaptern sind die Bedingungen
des Basismodells und die Rechte an den verwendeten Trainingsdaten zu berücksichtigen.
