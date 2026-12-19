# Ingesta local

`python -m src.ingestion.local B` carga el artefacto NDJSON del extractor en SQLite. La tabla `orders_raw` conserva cada línea original y permite consultar el contenido de `payload`; `loads` conserva un manifiesto por lote. El SHA-256 corresponde a los bytes exactos del archivo. Un reintento con esos mismos bytes no escribe filas; una modificación falla.

Esta capa valida la estructura y la unicidad, no convierte importes ni ejecuta controles financieros. El cargador es local; el procedimiento para el futuro adaptador BigQuery está en [De la exportación a Bronze](../../docs/03-ingesta.md).
