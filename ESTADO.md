# Punto de partida

## Repositorio
Público en https://github.com/Danzstorm/pipeline-guardian. `main` está protegida: exige PR, el check `local` en verde, la aprobación de un code owner y resolver las conversaciones (los administradores quedan exentos). `CODEOWNERS` cubre contratos, pruebas, assertions, el control del productor, `.github` y `AGENTS.md`. Secret scanning y protección de push activos. El estado de Terraform, `terraform.tfvars` y `local-data/` no se versionan.

## Entrega 4 · Agente — verificada con Gemini real (19/12/2026)
- `src/agent/tools.py` define siete herramientas atadas al incidente autorizado; el modelo no elige recursos. El servidor aplica 10 llamadas, 2 propuestas y un plazo. La equivalencia se exige por el campo `meaning` del contrato (`contracts/sales-orders.json`, versión legible por máquina de `02-contrato.md`), nunca por el nombre. El candidato solo reescribe el bloque `MAPPING` de `dataform/includes/amount.js`, y solo se puede proponer el último hash validado sin regresiones. Ninguna herramienta publica.
- `src/agent/session.py` deduplica por `incident_id`. Un modelo que falla o no responde escala, y las etapas que no son ASSERTION escalan sin consultar al modelo. La traza guarda herramientas, argumentos y estado, sin datos de clientes.
- `src/agent/adk.py` es el adaptador de ADK 2.17.1 (`MODEL_ID`). `src/agent/sandbox.py` contiene el perfilador de BigQuery (solo conteos, vía `JSON_KEYS`) y el validador Dataform con sufijo `sbx_<hash>`, que borra el sandbox al terminar. CLI: `python -m src.agent`.
- Pruebas: `tests/test_agent.py` (13: contrato ausente, nombre parecido con otro significado, dos propuestas fallidas, modelo sin respuesta, reincidencia, presupuesto, plazo, regresión, evidencia válida) y `tests/test_agent_adk.py` (3). Suite: 67 OK. El CI instala `requirements-agent.txt`.
- **Ejecución real** con `gemini-3.8-flash` en Vertex AI (`GOOGLE_CLOUD_LOCATION=global`; en `us-central1` devuelve 404) contra BigQuery y Dataform reales:
  - `sales-b-001`: Gemini leyó el fallo, el perfil, la transformación y el contrato v2 y v1, validó `2 -> amount` y envió la propuesta (7 llamadas, 1 propuesta). Sandbox: A 150, B 200, C bloqueado; referencia: A 150, B y C bloqueados.
  - `sales-b-002` con el contrato sin v2: escaló tras `read_contract(2)` = missing, sin validar ni proponer (5 llamadas).
- Pendiente: la propuesta se guarda en un JSON; abrir el PR real con GitHub App es la entrega 5. `ops.incidents` sigue en memoria (`IncidentRegistry`). El agente todavía no está desplegado en Cloud Run ni lo invoca Workflows. Se habilitó `aiplatform.googleapis.com` vía Terraform.

## Entrega 3 · Calidad con Dataform — verificada en BigQuery real (19/12/2026)
Proyecto en `dataform/` (Dataform core 3.2.1, `workflow_settings.yaml`). El lote llega por la variable `batch`, validada en `includes/batch.js`: un valor distinto de A, B o C no compila. Fuentes declaradas: `bronze.orders_raw` y `bronze.loads`. `ops.producer_controls` contiene el control del productor (A: 2 y S/ 150; B: 2 y S/ 200; C sin total certificado).

- `staging.stg_orders` renderiza el importe desde el mapeo estructurado de `includes/amount.js`, que contiene solo la v1. El resultado es exactamente la expresión inicial de `docs/04-dataform.md`.
- El candidato `dataform/candidates/amount.js` solo agrega `2: "amount"`, que es lo que el agente podrá proponer. La plantilla de renderizado y las assertions no cambian.
- Nueve assertions en `ops`: unicidad, pedido en un solo lote, obligatorios, tipo JSON por versión, formato decimal, moneda y estado, importe no nulo, conteo contra `bronze.loads` (con LEFT JOIN para lotes vacíos o sin registro) y conciliación con el productor.
- `silver.orders` es incremental con MERGE por `order_id` y depende explícitamente de las nueve. `gold.sales_by_batch` es incremental por `batch_id` y `currency`, y recalcula desde Silver.

`tests/test_dataform_graph.py` (7 pruebas) compila el grafo real y comprueba que todo camino a Silver o Gold pasa por las nueve assertions. Si falta el CLI, se omiten; `ci.yml` lo instala. Suite completa: 51 pruebas OK.

Ejecución real con `dataform run --vars=batch=X` y credenciales ADC (`dataform/.df-credentials.json`, ignorado en Git):
- **v1 en los datasets reales:** A publica. B falla en `assert_amount_not_null` (2 filas) y en la conciliación. C falla en importe, formato (`N/D`) y conciliación. Silver y Gold contienen solo A = 2 pedidos y S/ 150. Este es el estado inicial de la demo.
- **Candidato con `--schema-suffix=candidate`:** A, B, B y C. Silver: A 150 y B 200. Gold: 4 pedidos y S/ 350, sin duplicar al repetir B. C sigue bloqueado por `N/D`. Después se borraron los datasets `*_candidate`.

Pendiente: la fase 09 aún no está conectada a Workflows, porque un repositorio Dataform en GCP necesita un remoto Git (entrega 5). Hoy se ejecuta con el CLI. Tampoco existe el registro en `ops.incidents` ni la invocación del agente (entrega 4). Sigue `coingecko_curated` en BigQuery, resto de la limpieza previa.

## Despliegue verificado en GCP — fases 01 a 08 (19/12/2026)
Proyecto `airflow-pipeline-project`, región `us-central1`, aplicado con `infra/` según `infra/README.md` (11 + 39 recursos). Imagen `us-central1-docker.pkg.dev/airflow-pipeline-project/pipeline-guardian/pipeline-guardian:latest` construida con Cloud Build. API privada `https://pg-api-kduqkdjdta-uc.a.run.app` (sin token responde 403). Scheduler `pg-nightly` creado y **pausado**. Estado de Terraform local en `infra/` (no versionar).

Ejecuciones reales de Workflows `pipeline-guardian`:
- Primer intento con A: FAILED por "IAM permission denied" de `pg-workflow` antes de lanzar jobs; cuenta recién creada. Reintento tras 60 s: SUCCEEDED. Tras un apply nuevo con cuentas nuevas, esperar la propagación de IAM.
- A, B y C: SUCCEEDED (`bronze_loaded`). Repetir A devolvió las mismas generaciones de manifiesto y no duplicó filas. Cada ejecución tarda unos 5 minutos por arranques en frío de tres jobs.

Verificación en BigQuery: `bronze.orders_raw` tiene 2 filas por lote. B: 2 sin total v1 y 0 sin total v2. C conserva `C2=N/D`. `bronze.loads` registra A, B y C, y no quedan tablas temporales. Pendiente: limpieza de CoinGecko sin verificar, alerta de presupuesto sin configurar (`billing_account`) y entrega 3 (Dataform sobre `bronze.orders_raw`).

## Traspaso de Cursor — fases 03 a 08 listas para aplicar (sin desplegar)
Decisión sobre el bloqueo de Workflows: no se crea un registro externo de ejecuciones. Cada etapa es idempotente (objetos create-only con recuperación, job de carga con ID reproducible y MERGE protegido por `bronze.loads`), así que una ejecución duplicada o reintentada converge al mismo estado. Workflows lee la generación del manifiesto con `googleapis.storage.v1.objects.get` después de que el job que lo escribió termina; el manifiesto nunca se sobrescribe e IAM (`objectCreator`) impide reemplazarlo o borrarlo.

- `src/loader/bigquery.py`: fase 08. Valida el manifiesto de llegada fijado por generación y el SHA-256 de los datos, carga a `bronze._load_<lote>_<hash>` con job ID `pg_load_<lote>_<hash>_<intento>` (ante timeout recupera el job existente), y hace MERGE más registro en `bronze.loads` en una transacción con rollback. Repetir devuelve `already_loaded`; hash distinto para un lote conocido se rechaza.
- `tests/test_bigquery_loader.py`: 9 pruebas con BigQuery y GCS falsos (A+B dos veces = 4 pedidos, C conserva `N/D`, respuesta perdida, MERGE fallido, datos alterados, generación incorrecta).
- `orchestration/pipeline.yaml`: Workflows 03 → 04 → 06 → 07 → 08 con overrides de argumentos y registro de la etapa que falla.
- `Dockerfile` y `.dockerignore`: una imagen para la API y los tres jobs.
- `infra/*.tf`: ver `infra/README.md`. `terraform validate` correcto con provider google 6.x.
- `requirements.txt` añade `google-cloud-bigquery`; todas las dependencias quedaron instaladas en `.venv/test`.

Pruebas: `.venv/test/Scripts/python.exe -m unittest discover -s tests`: 44 aprobadas (35 previas). No probado: construcción Docker (daemon apagado), sintaxis de Workflows contra el servicio real, permisos IAM reales (`run.jobsExecutorWithOverrides` + `run.viewer` para el sondeo del conector), ni ninguna ejecución en GCP. No se aplicó Terraform ni se crearon recursos. La limpieza de CoinGecko (datasets BigQuery y buckets restantes) sigue sin verificar.

Siguiente paso: confirmar con el usuario y aplicar según `infra/README.md`, luego ensayar A, B y C en la nube. Después, entrega 3 (Dataform).

## Traspaso para Cursor — productor ejecutable
`python -m src.generator.cloud B --bucket SOURCE` genera el lote determinista y publica origen y manifiesto create-only con recuperación de escrituras parciales; imprime la generación del manifiesto. Repeticiones idénticas se recuperan y los conflictos se rechazan. `tests/test_cloud_manifest.py` prueba la entrada inyectada y el rechazo antes de escribir; 35 pruebas locales pasaron en Python 3.12.13. RED: dos pruebas fallaron al faltar el módulo. No se ejecutó el CLI con SDK/GCS reales.

Workflows sigue **sin implementar**: imprimir la generación en el log de un Cloud Run Job no es un canal estructurado hacia el orquestador. El conector documentado `googleapis.run.v1.namespaces.jobs.run` admite overrides y espera el resultado, pero no resuelve por sí solo deduplicación ni recuperación inequívoca tras timeout de aceptación. Antes de implementarlo, definir un registro de ejecución externo y atómico que registre batch, ejecución y generación, controlar las carreras de concurrencia, y probar resultado incierto sin crear un segundo job. Permitir que Workflows lea el objeto actual sin fijación ni garantizar IAM/inmutabilidad no constituye entrega confiable de generación. Ver documentación https://docs.cloud.google.com/workflows/docs/tutorials/execute-cloud-run-jobs . No se crearon recursos ni se modificó Google Cloud.

## Traspaso para Cursor — extractor autenticado y landing GCS
`python -m src.extractor.cloud A --bucket SOURCE --manifest-generation GENERATION --api-url https://SERVICE --audience https://SERVICE --landing-bucket LANDING` invoca `run_landing`: solicita un ID token a Google para la audiencia indicada, envía Bearer por HTTPS sin seguir redirecciones, verifica el origen y publica NDJSON y manifiesto create-only. La identidad debe tener `run.invoker`; proteger origen, llegada y entrega de generación mediante IAM y configuración de retención. La audiencia debe ser el identificador exacto permitido del servicio. No imprimir ni almacenar tokens. La opción anterior `--output` se conserva como ruta local y NO autentica la API; no usarla contra el servicio privado.

Pruebas locales con transporte HTTP y buckets falsos: 33 aprobadas en Python 3.12.13; se verifican audiencia, cabecera, URL HTTPS, token ausente y publicación. NO se probaron SDK/credenciales reales, permisos, Cloud Run ni GCS; Context7 no respondió, se consultó documentación oficial de autenticación de Cloud Run. `google-auth` y `requests` se declararon en requirements, pero deben instalarse en el entorno de ejecución. El token se solicita una vez por ejecución y puede expirar en extracciones largas: gestionar refresco antes de producción. Continúan pendientes el comando del productor, Workflows, Terraform, BigQuery, y prueba real completa. El estado de limpieza de recursos previos y costos no está confirmado.

## Traspaso para Cursor — salida GCS (avance parcial)
`src/extractor/cloud.py:extract_to_landing` valida origen y páginas contra el manifiesto fijado, escribe el NDJSON en un bucket de llegada inyectado con precondición create-only y publica al final un manifiesto con conteo, SHA-256 y generaciones de origen y destino. Reintentos idénticos reutilizan objetos y los conflictos se rechazan; el manifiesto es la señal de finalización, no la mera presencia del NDJSON. Si falla la publicación del manifiesto puede quedar el objeto de datos, recuperable por un reintento idéntico. `tests/test_cloud_manifest.py` prueba el flujo y el rechazo sin publicación con bucket simulado. Baseline: 29 pruebas; tras cambio: 31 pruebas exitosas en Python 3.12.13 con `.venv/test/Scripts/python.exe -m unittest discover -s tests -q`. No hubo prueba GCS real ni despliegue.

Pendiente prioritario: integrar `extract_to_landing` en una entrada ejecutable de Cloud Run Job, añadir autenticación OIDC a la API privada con audiencia correcta y credenciales de identidad de servicio, integrar el generador con `publish_source`, propagar la generación confiable del manifiesto a través de Workflows y esperar estados terminales, implementar Terraform e IAM de mínimo privilegio y validar recuperación de timeout. La API de demo tiene `fail` y no es apta para producción. Instalar y probar SDK de Google Cloud con credenciales adecuadas antes de una integración real. Confirmar proyecto, región, cuotas, identidad federada, coste y limpieza pendiente antes de aplicar; no se crearon recursos ni se aseguró costo cero. No usar este avance como flujo productivo.

## Avance: recuperación de objetos GCS y entrada de extracción
`src/extractor/cloud.py` recupera escrituras create-only tras fallo o resultado incierto solo si el objeto existente fijado por generación coincide byte por byte; rechaza conflictos. Añade una entrada CLI que requiere bucket, generación explícita del manifiesto, URL y destino local. `requirements.txt` declara google-cloud-storage. La suite local con Python 3.12 ejecutó 29 pruebas exitosas usando un bucket simulado (incluye fallo después de subir y conflicto). No se instaló ni probó el SDK contra GCS real en este avance. No hay despliegue ni prueba de IAM, retención, autenticación de Cloud Run, ni entrega confiable de la generación; el productor y Workflows aún no invocan este flujo. El destino sigue siendo local, no Storage de llegada.

## Incremento: publicación atómica y adaptador de manifiesto de origen
`src/extractor/local.py` publica mediante archivo temporal en el mismo directorio y operación atómica sin reemplazo: un conflicto se rechaza y una repetición idéntica no reescribe el destino. Los sistemas de archivos deben soportar rename sin reemplazo en Windows o hard links en POSIX; si no, la publicación falla sin cambiar el destino. Una extracción fallida no borra el archivo anterior.

`src/extractor/cloud.py` incorpora funciones inyectables para publicar desde el productor datos y manifiesto mediante precondición de creación en Cloud Storage, fijar las generaciones del manifiesto y del objeto de origen, y validar conteo y SHA-256 antes de publicar el resultado extraído. Las pruebas usan un bucket falso, no credenciales ni servicios de Google Cloud. El llamador debe entregar una generación de manifiesto confiable y un bucket configurado con IAM apropiado y controles de retención; la generación por sí sola no autentica al productor. La publicación de origen aún no reanuda una escritura parcial ni es idempotente frente a un objeto existente. No hay CLI ni orquestador conectados al adaptador, SDK instalado como dependencia del proyecto, bucket creado, permisos verificados ni prueba de integración en nube. No usar como flujo de producción todavía.

Pruebas ejecutadas desde la raíz: `.venv/test/Scripts/python.exe -m unittest discover -s tests -v`: 25 pruebas aprobadas con Python 3.12.13; advertencia preexistente de Starlette. Archivos nuevos: `src/extractor/cloud.py`, `tests/test_cloud_manifest.py`; modificados: `src/extractor/local.py`, `tests/test_manifest_flow.py`, este estado. Siguiente paso: recuperación idempotente de publicación parcial, integración de productor/API/extractor y orquestación, permisos/retención y pruebas con GCS real antes de afirmar confianza o despliegue.

## Conteo de origen en la extracción local
La API local expone `/manifest` desde `demo/fixtures/manifests.json`, un control fijo de la demo separado de las páginas. `src/extractor/local.py` consulta ese manifiesto en el comando habitual, valida lote y conteo positivo y compara el total recibido antes de escribir. `tests/test_manifest_flow.py` cubre éxito y repetición, página terminal truncada y manifiestos ausentes o inválidos. Pruebas en CPython 3.12.13: 15 anteriores y 18 posteriores; las pruebas nuevas fallaron inicialmente por ausencia de la ruta y del flujo. Sigue la advertencia de Starlette/httpx. No hay validación en GCP: el manifiesto estático es solo una simulación local, sin autenticación ni versionado inmutable. Un archivo anterior no se borra ante un intento fallido; la orquestación futura debe impedir cargarlo cuando falle la extracción.

## Avance parcial de extracción
`src/extractor/local.py` permite comprobar un conteo independiente opcional y omite el parámetro `fail` salvo en el ensayo explícito de 503. `tests/test_extractor_guard.py` cubre un lote truncado y la ausencia de ese parámetro en la petición normal. La prueba completa local con Python 3.12 pasó 15 pruebas; persiste la advertencia de Starlette/httpx. El conteo aún no está conectado a un manifiesto de origen ni es obligatorio en el comando local; no existe un extractor de producción y no se ha probado en nube. Pendiente: integrar el conteo obligatorio en la ruta de producción, adaptadores, infraestructura y Workflows de la entrega 2.
Probado con Python 3.12 en entorno local con dependencias instaladas. Pasaron seis pruebas de unittest y una prueba HTTP real en localhost con 503 simulado, reintento exitoso, dos páginas y repetición del lote B. Starlette advierte que su integración de TestClient con httpx está en desuso. Revisar al actualizar dependencias.

Pendiente de ejecutar en GitHub el workflow ci.yml. Faltan la carga a Bronze, Dataform, Terraform, Workflows, el agente Gemini y la integración con GitHub App. El simulador no llama a esos servicios.

## Entrega 1 · Ingesta reproducible

- `src/ingestion/local.py` carga NDJSON a SQLite desde el artefacto del extractor, conserva el JSON original y registra lote, SHA-256 y número de filas en la misma transacción.
- `tests/test_ingestion.py` verifica que dos ejecuciones de A y B dejan cuatro pedidos, que Bronze conserva `N/D` en C, que los datos inválidos y el hash modificado se rechazan, y que un error al registrar la carga revierte las filas insertadas.
- `python -m unittest discover -s tests -v` en CPython 3.12.13: seis pruebas de base antes del cambio y once correctas después. Las cinco pruebas nuevas fallaron primero sin el cargador. Persiste la advertencia de Starlette descrita arriba.
- Evidencia local de SQLite y CLI; no se desplegaron recursos ni se verificó BigQuery con estas pruebas.

Siguiente paso: entrega 2 en `prompts/FASES.md`, servicios de nube, Terraform y orquestación.

## Entrega 2 - avance parcial
Generador puro agregado en src/generator/__init__.py; tests/test_generator.py valida A/B/C, repeticion y rechazo de lote desconocido. Baseline: 11 pruebas; despues: 13 pruebas aprobadas con Python 3.12.13, advertencia previa de Starlette. Son pruebas locales; no hay despliegue verificado. Pendiente: interfaz de generador, contenedores, adaptadores, Terraform, Workflows y pruebas de integracion solicitadas.
