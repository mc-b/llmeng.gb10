---
command: /ot-spec-light-stories
name: 'Open Terminal - Spec Light - Scrum User Stories erstellen'
type: action
scope: webshop
---

Arbeite ohne Rückfragen in Open Terminal unter `$HOME/minishop`. Verwende den festen Kubernetes-Namespace `minishop`. Erhalte bestehende Arbeit.

Wechsle mit `cd "$HOME/minishop"` ins Projekt. Lies `AGENTS.md` und `SPEC.md`. Fehlt die Spec, nenne `/ot-spec-light-plan` und stoppe.

Erstelle in `STORIES.md` ein priorisiertes Backlog für einen Demo-Sprint. Formuliere ein kurzes Sprintziel und fünf kleine User Stories für Katalog, Warenkorb, Checkout, Bestandsprüfung mit Reset und Kubernetes-Betrieb. Übernimm die Architektur aus der Spec. Die Betriebsstory verlangt `k8s/minishop.yaml`, das Standardimage `python:3.12-slim`, Code und Mock-Daten in der ConfigMap, einen Init-Container und NodePort ohne Docker-Build.

Pro Story genügen Checkbox, stabile ID wie US-01, Titel, Priorität, ein Satz «Als … möchte ich …, damit …» und zwei bis drei prüfbare Akzeptanzkriterien im Format «Gegeben – Wenn – Dann». Verwende konkrete Werte aus der Spec.

Beispiel für den Warenkorb

> Als Kundin möchte ich die Menge ändern, damit ich das neue Total vor der Bestellung sehe.
> Gegeben ist ein lieferbarer Artikel zu CHF 12.50. Wenn ich die Menge auf zwei setze, dann zeigt der sonst leere Warenkorb CHF 25.00 an.

Eine Story ist erledigt, wenn alle Kriterien nachweislich erfüllt sind. Erhalte bei Wiederholung gültige IDs und Prüfergebnisse. Öffne betroffene Stories bei geänderten Kriterien erneut. Zeige das Backlog in einer kurzen Tabelle. Noch keinen Code schreiben. Nächster Befehl ist `/ot-spec-light-implement`.
