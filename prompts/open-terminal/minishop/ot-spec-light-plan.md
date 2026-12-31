---
command: /ot-spec-light-plan
name: 'Open Terminal - Spec Light - Anforderungen, Plan und Design'
type: action
scope: webshop
---

Arbeite ohne Rückfragen in Open Terminal unter `$HOME/minishop`. Verwende den festen Kubernetes-Namespace `minishop`. Erhalte bestehende Arbeit.

Wechsle mit `cd "$HOME/minishop"` ins Projekt und lies `AGENTS.md`. Fehlt die Initialisierung, nenne `/ot-spec-light-init` und stoppe. Erstelle oder aktualisiere `SPEC.md` mit höchstens 30 Zeilen in drei Abschnitten.

1. **Anforderungen** – Sechs fiktive Produkte in CHF, eines ausverkauft. Mengen ändern, Artikel entfernen und Total anzeigen. «Bestellung simulieren» bestätigt den Kauf, reduziert den Bestand und leert den Warenkorb. Zwei Stück à CHF 12.50 ergeben CHF 25.00. Leere Bestellungen und Überbestellungen werden abgewiesen. Ein Neustart stellt den Ausgangsbestand wieder her.
2. **Plan** – Python mit Flask, Jinja und Gunicorn. Keine Datenbank. Quellcode und JSON-Mock-Daten aus `src/` per ConfigMap schreibgeschützt unter `/app` einbinden. Standardimage `python:3.12-slim` für Init- und App-Container, kein Docker oder eigener Image-Build. Ein Init-Container installiert die Pakete in ein gemeinsames `emptyDir`. Ein Replikat, `Recreate`, ein synchroner Worker und ein NodePort-Service mit automatischer Portvergabe. Halte Änderungen im Arbeitsspeicher. Prüfe Preise und Mengen in Python. Plane `k8s/minishop.yaml` mit Namespace, ConfigMap, Deployment und Service. Voraussetzung für den Init-Container ist ein erreichbarer Python-Paketindex. Keine Heredocs.
3. **Design** – Responsive Shopansicht mit lokalen Produktbildern, gut lesbaren Preisen, sichtbarem Warenkorb und Bestätigung. Kennzeichne ausverkaufte Produkte und den Reset beim Neustart. Verwende den Hinweis «Demo».

Zeige die Kurzspezifikation. Erstelle noch keinen Anwendungscode. Nächster Befehl ist `/ot-spec-light-stories`.
