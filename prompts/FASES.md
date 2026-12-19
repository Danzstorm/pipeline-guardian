# Encargos para Codex
Usa un bloque por sesión. Conserva AGENTS.md y ESTADO.md en la raíz del repositorio.

## Entrega 1 · Ingesta reproducible
Lee docs/03-ingesta.md. Implementa en src/ingestion un cargador local con SQLite que reciba el NDJSON de src/extractor/local.py. Genera un manifiesto con lote, SHA-256 y número de filas. Haz una transacción para Bronze y el registro de cargas. Rechaza lote vacío, JSON inválido, IDs repetidos y hash distinto para un lote existente. Prueba rollback y repetición. A y B deben dejar cuatro pedidos tras dos ejecuciones. C conserva N/D en Bronze. Integra el comando en README y tests.

## Entrega 2 · Servicios y orquestación
Lee infra/README.md y orchestration/README.md. Extrae el generador a src/generator sin efectos al importar. Prepara Dockerfiles de generador, API y extractor, adaptadores de Storage y BigQuery, Terraform y Workflows para 01 a 08. Simula un timeout después de aceptar el job y verifica que se recupera el mismo ID. Prueba 503, página perdida, volumen bajo y repetición. Valida localmente lo disponible sin aplicar infraestructura.

## Entrega 3 · Calidad
Implementa docs/04-dataform.md en dataform/. Mantén la transformación v1 como punto de partida y la corrección en un candidato separado. Prueba que las assertions bloquean B y C inicialmente y solo C con el candidato. Comprueba que repetir B no incrementa Gold. No presentes resultados locales como pruebas reales de BigQuery.

## Entrega 4 · Agente
Implementa docs/05-agente.md en src/agent. Empieza con un cliente falso y luego añade el adaptador ADK configurable por MODEL_ID. Prueba contrato ausente, dos propuestas fallidas, modelo sin respuesta, reincidencia y evidencia válida. Ningún caso puede publicar directamente. Conserva trazas de herramientas y decisiones sin datos de clientes.

## Entrega 5 · GitHub y recuperación
Implementa docs/06-github.md. Reutiliza ci.yml. Haz que el disparo manual invoque el mismo Workflows de 02. Prueba que cambios a contratos o pruebas no puedan entrar en un PR del agente. Usa dobles de GitHub App y GCP. Tras la aprobación, vuelve a procesar B desde Bronze y valida A+B. Documenta la configuración externa pendiente.

## Entrega 6 · Ensayo integrado
Ensaya docs/07-demo.md. Entrega una tabla con resultados locales, pruebas en nube pendientes y pasos de limpieza. Para un despliegue solicitado por separado, confirma proyecto, región, cuotas, identidad federada y coste antes de aplicar. Verifica el estado real de cada ejecución y guarda evidencia sin secretos.
