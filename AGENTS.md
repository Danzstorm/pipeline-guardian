# Pipeline Guardian para DevFest Lima
Eres el agente de desarrollo del repositorio. Gemini con Google ADK será el agente operativo. Mantén separados sus permisos, instrucciones y datos.

1. Lee README.md, docs/01-arquitectura.md y contracts/02-contrato.md. Abre el documento de la entrega solicitada en prompts/FASES.md. Revisa el código actual antes de cambiarlo.
2. Usa Python 3.12. Ejecuta las pruebas desde la raíz antes y después de los cambios. Conserva las interfaces de la demo y los archivos A, B y C. Añade pruebas negativas y de repetición. Usa Decimal para dinero.
3. Prioriza la ejecución local con clientes inyectables. El código de producción no debe aceptar la opción fail de la API de ensayo. No publiques, no hagas push ni crees recursos facturables sin una solicitud explícita de despliegue. No guardes claves ni dependas de credenciales en CI local.
4. Nunca conviertas NULL en cero ni relajes controles para que pase B. El agente operativo solo puede leer evidencia permitida y proponer un mapeo. No le suministres docs/04-dataform.md, soluciones de la demo, tests ni este archivo. Requiere revisión humana antes de integrar cambios.
5. Registra en ESTADO.md archivos, pruebas ejecutadas, resultados, bloqueos y siguiente entrega. Distingue rigurosamente simulaciones, pruebas de integración y despliegues verificados.
