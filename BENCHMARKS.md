# **KB – Performancevergleich DGX Spark, Terra und DL385**

## **Gesamtübersicht**

| Verarbeitung        | Dateien   | Chunks    | DGX Spark   | HP 800 G9 (RTX3050Ti) | Terra Mini PC | VM DL385 (4 CPU) | VM DL385 (8 CPU) |
| ------------------- | --------- | --------- | ----------- | --------------------- | ------------- | ---------------- | ---------------- |
| Dokumente           | 145       | 2’536     | 0:02:31     | 0:02:18               | 0:32:42       | 0:21:15          | 0:27:42          |
| Sourcecode          | 789       | 6’347     | 0:00:04     | 0:00:03               | 0:00:09       | 0:00:06          | 0:00:05          |
| Images              | 83        | 83        | 0:09:29     | 0:07:11               | 0:08:19       | 0:06:53          | 0:07:10          |
| **RAG total**       | **1’017** | **8’966** | **0:09:56** | **0:09:32**           | **0:41:10**   | **0:22:47**      | **0:28:51**      |
| **Qdrant gesamt ≈** | **1’017** | **8’966** | **0:05:36** | **0:13:29**           | **2:29:41**   | **2:29:26**      | **1:02:00**      |
| **Gesamtdauer ≈**   |           |           | **0:15:32** | **0:23:01**           | **3:10:51**   | **2:52:13**      | **1:30:51**      |

## **Relative Performance**

DGX Spark als Referenz (Faktor 1.0), bezogen auf die Laufzeit:

| Verarbeitung     | DGX Spark | HP 800 G9 | Terra Mini PC | VM DL385 (4) | VM DL385 (8) |
| ---------------- | --------- | --------- | ------------- | ------------ | ------------ |
| RAG-Aufbereitung | 1.0       | **0.96**  | 4.1           | 2.3          | 2.9          |
| Qdrant           | 1.0       | **2.4**   | 26.7          | 26.7         | 11.1         |
| Gesamtlaufzeit   | 1.0       | **1.5**   | 12.3          | 11.1         | 5.8          |


## **Durchsatz im Vergleich**

Aufgrund der unterschiedlichen Anzahl Chunks ist der Durchsatz für den Vergleich besonders interessant.

| Verarbeitung                | DGX Spark | HP 800 G9 | Terra Mini PC | VM DL385 (4) | VM DL385 (8) |
| --------------------------- | --------- | --------- | ------------- | ------------ | ------------ |
| Dokumente (Chunks/s)        | 16.8      | **41.9**  | 1.3           | 2.0          | 1.5          |
| RAG-Aufbereitung (Chunks/s) | 15.0      | **18.7**  | 3.6           | 6.6          | 5.2          |
| Qdrant (Chunks/s)           | **26.7**  | 13.2      | 1.0           | 1.0          | 2.4          |
| Gesamt (Chunks/s)           | **9.6**   | 7.8       | 0.8           | 0.9          | 1.6          |

## **Hochgerechnete Durchlaufzeiten pro 1’000 Einheiten**

| Verarbeitung           | DGX Spark   | HP 800 G9 (RTX 3050 Ti) | Terra Mini PC | VM DL385 (4 CPU) | VM DL385 (8 CPU) |
| ---------------------- | ----------- | ----------------------- | ------------- | ---------------- | ---------------- |
| 1’000 Dokumente        | 0:17:21     | **0:07:10**             | 3:45:31       | 2:26:33          | 3:11:02          |
| 1’000 Chunks (Qdrant)  | **0:00:37** | 0:01:16                 | 0:16:42       | 0:16:40          | 0:06:55          |
| 1’000 Dateien (Qdrant) | **0:05:30** | 0:13:01                 | 2:27:11       | 2:26:56          | 1:00:58          |

Die Bildverarbeitung erfolgte bei allen Plattformen auf derselben NVIDIA GB10 und dauerte durchschnittlich 5.64 Sekunden pro Grafik bzw. rund **1 Stunde und 34 Minuten pro 1’000 Grafiken**.

## **Fazit**

- **DGX Spark:** Schnellste Plattform für die vollständige KB-Pipeline, insbesondere bei Qdrant.
- **HP 800 G9 (mit RTX 3050 Ti):** Schnellste Plattform bei der RAG-Aufbereitung. Bei der Dokumentenaufbereitung erreicht der HP den 2.5-fachen Durchsatz.
- **DL385-01:** Bereits mit 4 vCPUs ist die RAG-Aufbereitung rund 1.8-mal so schnell wie auf dem Terra Mini PC. Bei der Bildverarbeitung erzielt die VM weiterhin das beste Ergebnis.
- **Terra Mini PC:** Langsamste Plattform im Gesamtvergleich.
- **Qdrant:** Der HP erreicht gegenüber den CPU-basierten Plattformen mit rund 1 Chunk/s einen etwa 13-fachen Durchsatz und rund 49 % des Durchsatzes des DGX Spark.

Der **HP 800 G9 ist eine leistungsfähige Alternative zum DGX Spark** für die KB-Pipeline. Bezogen auf den Gesamtdurchsatz erreicht er rund 81 % der Leistung des DGX Spark und übertrifft die übrigen getesteten Plattformen deutlich.

Die Ergebnisse beziehen sich auf die gesamte Verarbeitungspipeline und nicht isoliert auf die CPU- oder GPU-Leistung.
