# 03 · De la exportación a Bronze
Para el evento, demo/generar.py simula un exportador del e-commerce. Cada línea es un objeto completo. Para la integración en la nube, conservar el generador detrás de FastAPI y conectar un extractor paginado con marca de agua y publicar un manifiesto al terminar. Avanzar la marca solo tras persistir el lote y su control.

## Primera carga manual en Bash
Requiere gcloud y bq autenticados, proyecto predeterminado correcto, dataset bronze existente y BUCKET definido sin gs://. Usar un bucket exclusivo para la demo. El comando de ejemplo carga A una sola vez.

```bash
set -eu
: "${BUCKET:?Define BUCKET}"
gcloud storage cp --no-clobber demo/fixtures/A.ndjson "gs://$BUCKET/orders/A/orders.ndjson"
bq load --source_format=NEWLINE_DELIMITED_JSON --max_bad_records=0 \
  bronze.orders_raw "gs://$BUCKET/orders/A/orders.ndjson" \
  'batch_id:STRING,source_version:INTEGER,payload:JSON'
```

No repetir bq load directamente sobre la tabla final. Para automatizar, usar el siguiente procedimiento en lugar de la carga manual.

1. Escribir objetos inmutables por lote y registrar URI, generación, hash, filas esperadas y batch_id. Rechazar un lote conocido con contenido distinto.
2. Lanzar un job con ID reproducible por lote e intento, con esquema explícito hacia una tabla temporal propia del lote. Ante timeout, recuperar primero el job existente. Solo un fallo confirmado permite otro intento.
3. Validar filas, ID del lote, claves y duplicados. Serializar la demo por lote. Insertar por MERGE sobre batch_id y order_id, y registrar la carga exitosa en la misma transacción. Evitar doble carga al reintentar.
4. Si falla el formato NDJSON, registrar LOAD_FAILED y detener Dataform. Si la carga ya terminó, reprocesar a partir de Bronze.

```sql
SELECT batch_id, source_version, COUNT(*) AS filas,
 COUNTIF(JSON_VALUE(payload,'$.total_amount') IS NULL) AS sin_total_v1,
 COUNTIF(JSON_VALUE(payload,'$.amount') IS NULL) AS sin_total_v2
FROM bronze.orders_raw
GROUP BY 1,2 ORDER BY 1
```

En B se esperan 2 filas, 2 sin total v1 y 0 sin total v2. El esquema físico sigue igual. Investigar las claves del JSON, además de INFORMATION_SCHEMA.

[Guía de carga de BigQuery](https://docs.cloud.google.com/bigquery/docs/loading-data-cloud-storage-json)
