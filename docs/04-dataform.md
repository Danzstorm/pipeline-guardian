# 04 · La consulta puede terminar bien y los datos estar mal
1. Declarar bronze.orders_raw como fuente. Parametrizar el lote mediante variables de compilación validadas contra el manifiesto. Usar un dataset de staging por ejecución y un prefijo exclusivo por PR en CI.
2. En dataform/definitions/staging/stg_orders.sqlx extraer order_id, currency y status mediante JSON_VALUE. Mantener batch_id y source_version. La expresión inicial del importe es `SAFE_CAST(JSON_VALUE(payload, '$.total_amount') AS NUMERIC)`. En B devuelve NULL en ambas filas.
3. Crear assertions que devuelvan las filas infractoras. Probar unicidad, tipo JSON según versión, obligatoriedad, formato decimal, moneda, estado, importes, cantidad de filas y conciliación con el control del productor. Comprobar también lotes vacíos desde el manifiesto mediante LEFT JOIN.
4. Declarar explícitamente las assertions como dependencias de la publicación de Silver. Vincular Gold a Silver. Incluir las dependencias al ejecutar acciones seleccionadas. Verificar en el grafo compilado que ningún camino permita saltar las pruebas.
5. Usar MERGE por order_id en Silver y por batch_id y currency en Gold con totales recalculados, nunca sumados al resultado previo. Para el MVP ejecutar los lotes secuencialmente. Comprobar que un mismo pedido no pertenezca a otro lote.
6. Tras el merge del PR, recompilar y ejecutar solo el lote afectado. Verificar que el total anterior de A permanezca igual.

## Solución de referencia para el expositor
No incluir esta respuesta en el contexto del agente. Esta expresión normaliza el importe. Las assertions anteriores siguen siendo necesarias.

```sql
CASE source_version
  WHEN 1 THEN SAFE_CAST(JSON_VALUE(payload, '$.total_amount') AS NUMERIC)
  WHEN 2 THEN SAFE_CAST(JSON_VALUE(payload, '$.amount') AS NUMERIC)
  ELSE NULL
END AS total_amount
```

**Aceptación** — B falla por dos nulos antes del cambio. Después, A y B concilian por separado y C sigue bloqueado. Un segundo procesamiento de B deja cuatro pedidos y S/ 350.00.

[Dependencias de assertions en Dataform](https://docs.cloud.google.com/dataform/docs/dependencies)
