# Infrastruktur-Skills

Diese Skills unterstützen bei Diagnose, Entwicklung und der Untersuchung der Projektinfrastruktur.

## Skills

| Skill | Aufgabe |
| --- | --- |
| [kubernetes-diagnostics](kubernetes-diagnostics/SKILL.md) | Diagnostiziert Kubernetes-Ressourcen, Pods, Events und Logs. |
| [helm-review](helm-review/SKILL.md) | Prüft Helm-Charts, Values und gerenderte Kubernetes-Manifeste. |
| [qdrant-analysis](qdrant-analysis/SKILL.md) | Untersucht Qdrant-Collections, Indizes und Payload-Strukturen. |
| [llm-diagnostics](llm-diagnostics/SKILL.md) | Diagnostiziert LLM-Endpunkte, Modellprofile und Tool-Aufrufe. |
| [jupyter-notebook](jupyter-notebook/SKILL.md) | Erstellt ausführbare und nachvollziehbare Jupyter-Notebooks. |
| [python-development](python-development/SKILL.md) | Entwickelt und testet Python-Programme im bestehenden Projekt. |

## Verwendung

Im Chat kann ein Skill mit `$` ausgewählt werden. Bei aktivierter Skills-Kategorie kann das Modell einen passenden Skill auch selbst laden. Zum Beispiel

> Untersuche die Pods im Namespace llmeng und fasse allfällige Fehler zusammen.

## Voraussetzungen

Die jeweiligen Werkzeuge und Zugriffe müssen in Open Terminal verfügbar sein, beispielsweise kubectl, Helm oder ein erreichbarer Qdrant-Endpunkt.

Die Skills werden beim Bootstrap aus dem Projekt importiert. Die einzelnen Arbeitsanweisungen stehen in den jeweiligen `SKILL.md`-Dateien.
