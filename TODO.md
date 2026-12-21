# TODO – Weiterentwicklung von llmeng

Die folgenden Punkte beschreiben mögliche Erweiterungen und Verbesserungen für llmeng. Die verlinkten Beispiele und Übungen dienen als Ausgangspunkt für die Integration.

## Integration

### Agents

LLM-basierte Agents sollen Aufgaben bearbeiten können, indem sie bei Bedarf Werkzeuge aufrufen und Informationen aus der Knowledge Base einbeziehen. Zu prüfen ist, wie sich die bestehenden Agent-Beispiele in llmeng integrieren und mit den vorhandenen Modell- und RAG-Diensten verbinden lassen.

**Beispiel:** [Agents im llmeng-Repository](https://github.com/mc-b/llmeng/tree/v2/08-agents)

### AutoShop MCP Server

Der AutoShop MCP Server soll als Werkzeug für LLMs und Agents eingebunden werden. Damit können modellgestützte Anwendungen auf die im MCP Server bereitgestellten AutoShop-Funktionen und -Daten zugreifen. Zu prüfen sind die Verbindung zu Open WebUI, die angebotenen Werkzeuge und ein praktisches Beispiel mit AutoShop.

**Beispiel:** [AutoShop MCP Server](https://github.com/mc-b/llmeng/blob/v2/05-mcp/30-autoshop-mcp-server.ipynb)

### IoT

IoT-Daten und Ereignisse sollen als Grundlage für praktische Anwendungen mit llmeng untersucht werden. Dazu können Sensordaten über eine Pipeline verarbeitet und für Fragen, Auswertungen oder Agents verfügbar gemacht werden. Zu klären ist, welche Daten gespeichert und über welche Schnittstelle sie angebunden werden.

**Beispiele:** [Knative und IIoT](https://gitlab.com/ch-tbz-wb/Stud/CnA/-/blob/main/2_Unterrichtsressourcen/D-Serving-Eventing/03-K-native-IIoT.ipynb?ref_type=heads) und [IoTKitM5-Pipeline](https://github.com/mc-b/IoTKitM5/tree/main/pipeline)

### Guardrails

Guardrails sollen Ein- und Ausgaben von LLM-Anwendungen anhand definierter Regeln prüfen und dadurch einen kontrollierten Umgang mit Modellen unterstützen. Zu untersuchen ist, wie sich das bestehende Beispiel mit TrustyAI und KServe auf die in llmeng eingesetzten Dienste übertragen lässt.

**Beispiel:** [TrustyAI und KServe](https://github.com/mc-b/llmeng/blob/v2/04-on-prem/20-trustyAI-kserve.ipynb)

### Alibi Explain und Alibi Detect

Alibi Explain bietet Verfahren, um Vorhersagen geeigneter Modelle besser zu verstehen. Alibi Detect unterstützt unter anderem das Erkennen von Ausreissern und Veränderungen in Daten. Zu prüfen ist, welche Verfahren sich für konkrete Modelle und Datentypen in llmeng eignen und wie sich daraus eine praktische Übung erstellen lässt.

**Dokumentation:** [Alibi Explain](https://docs.seldon.ai/alibi-explain) und [Alibi Detect](https://docs.seldon.ai/alibi-detect)

### Kubeflow

Eine Kubeflow-Pipeline soll die einzelnen Schritte einer RAG-Aufbereitung als nachvollziehbaren Workflow verbinden. Zu prüfen ist, wie sich das bestehende Beispiel mit den aktuellen Schritten für Synchronisierung, Extraktion und Qdrant-Indexierung in llmeng abbilden lässt.

**Beispiel:** [Kubeflow-Pipeline für RAG](https://github.com/mc-b/llmeng/blob/v2/06-rag/42-kubeflow-pipeline-rag.ipynb)

### Office-Dateien aus Open WebUI erstellen

Nutzende sollen aus einer Unterhaltung heraus beispielsweise Word-Dokumente und Excel-Dateien erstellen und herunterladen können. Open WebUI dokumentiert dafür bereits Möglichkeiten mit Code Interpreter beziehungsweise Open Terminal. Zu prüfen ist, welche Funktionen und Abhängigkeiten in der eingesetzten llmeng-Installation verfügbar sind und wie sie aktiviert und für die Kurse bereitgestellt werden können. Falls die vorhandenen Möglichkeiten nicht ausreichen, kann ein zusätzlicher MCP Server für die gewünschten Dateiformate und Arbeitsabläufe ergänzt werden.

**Dokumentation:** [Dokumente und Dateien mit Open Terminal erstellen](https://docs.openwebui.com/features/open-terminal/use-cases/creating-files/) und [Code Execution in Open WebUI](https://docs.openwebui.com/features/chat-conversations/chat-features/code-execution/)

## Fixes

### Persistente Speicherverwaltung

Die bisherigen `hostPath`-Verzeichnisse sollen daraufhin überprüft werden, wie sie durch PersistentVolumes und PersistentVolumeClaims mit einer geeigneten StorageClass ersetzt werden können. Longhorn ist als mögliche Speicherlösung zu prüfen. Dabei sollen die bestehenden Daten, Zugriffsrechte, Sicherung und Wiederherstellung sowie der Betrieb auf einem oder mehreren Nodes berücksichtigt werden.

**Beispiel:** [Longhorn im CnA-Kurs](https://gitlab.com/ch-tbz-wb/Stud/CnA/-/blob/main/2_Unterrichtsressourcen/A-infra/06-longhorn.ipynb)
