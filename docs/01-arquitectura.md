# Arquitectura de Pipeline Guardian
![Arquitectura general](Arquitectura.png)

Diseño objetivo. Las etapas 03 a 07 tienen una versión local. La nube se construye por fases.

| Fase | Componente | Evidencia de salida |
|---|---|---|
|01|Cloud Scheduler a las 03:00 de Lima|Clave estable por fecha y turno|
|02|Workflows|Invoca el generador, espera su fin y luego lanza extracción|
|03|Python y Faker en Cloud Run Job|Lote con versión y pedidos deterministas para la demo|
|04|Cloud Storage privado del comercio|Archivo de origen inmutable|
|05|FastAPI, servicio privado de Cloud Run|GET /orders?batch=B&page=1&size=1, items y next_page|
|06|Extractor en otro Cloud Run Job|Verifica páginas, IDs y reintentos|
|07|Cloud Storage de llegada|orders/B/orders.ndjson consolidado y manifiesto final|
|08|BigQuery Bronze|orders_raw con JSON intacto y registro de carga|
|09|Dataform|Staging por lote y controles de conciliación|
|10|Gemini en Vertex AI con ADK en Cloud Run|Diagnóstico, propuesta validada o escalamiento|
|11|GitHub App y Actions|PR, pruebas aisladas y revisión humana|
|12|BigQuery Silver y Gold|Pedidos únicos y ventas conciliadas|

Si pasa 09, seguir a 12 sin modelo. Si falla, Workflows registra el incidente en ops.incidents e invoca 10. Tras aprobar 11, volver a 09 leyendo Bronze. Si falta evidencia, mantener el bloqueo. Un 503 transitorio antes de escribir admite un reintento del mismo lote. Si llegan 1.000 pedidos de 10.000 esperados, bloquear antes de publicar y verificar paginación. El umbral de la demo es una caída de al menos 50 %.

La presentación ilustra archivos por página. El MVP consolida las páginas en un único objeto antes de cargarlo. Si se persisten páginas intermedias, excluirlas del patrón de carga para evitar duplicados.
