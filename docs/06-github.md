# 06 · Del incidente al despliegue
## pipeline.yml
1. Empezar con workflow_dispatch y lote A, B o C. Conservar el SHA. Autenticar GitHub con OIDC y Workload Identity Federation restringida al repositorio y referencia autorizados.
2. Invocar el flujo de Workflows que coordina el cargador idempotente y consultar el estado del job hasta que termine. Compilar Dataform para el SHA seleccionado, iniciar la ejecución y consultar su estado terminal. No confundir la aceptación de la solicitud con éxito.
3. Si falla, consultar la acción exacta. Workflows debe enviar un único evento autenticado al endpoint privado de Cloud Run con ID determinista. Mantener rojo el workflow original. Ante timeout o cancelación confirmar el estado antes de repetir acciones.

## pr-validation.yml
Al abrir o actualizar un PR desde una GitHub App, verificar primero rutas, hash y plantilla del cambio. Rechazar cualquier cambio a pruebas, permisos, workflows o contratos. Ejecutar pruebas desde una base confiable con datos sintéticos y permisos exclusivos de sandbox. No ejecutar código de PR con secretos de despliegue. Comprobar A y B válidos y C rechazado por la razón prevista. Adjuntar resultados al PR. Exigir revisión humana y checks obligatorios en main.

## deploy.yml
Al integrar en main, verificar que el incidente sigue abierto, que el cambio aprobado coincide y que el lote permanece disponible. Ejecutar Dataform usando el commit integrado sobre B ya cargado. Comparar pedidos, suma y duplicados. Marcar RESOLVED únicamente si todo concilia. Si falla, detener, conservar evidencia y escalar sin volver a abrir el mismo PR.

## deploy-agent.yml
Construir y probar el servicio en cambios a su directorio. Publicar imagen inmutable en Artifact Registry y desplegar una revisión de Cloud Run. Probar autenticación y llamada simulada antes de dirigir tráfico.

**Separación de secretos** — El servidor de integración usa tokens temporales de instalación de GitHub App. Guardar la clave de firma en Secret Manager. Restringir la App al repositorio de demo, proteger main y eliminar cualquier bypass. No imprimir credenciales ni pasar tokens a Gemini.

[Eventos de GitHub Actions](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)
