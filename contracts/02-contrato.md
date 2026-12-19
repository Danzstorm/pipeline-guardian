# 02 · Contrato simulado del equipo de ventas
Este documento representa evidencia del productor. En un proyecto real debe versionarse y aprobarse independientemente del agente.

| Versión | Campo autorizado | Tipo de origen | Significado |
|---|---|---|---|
| 1 | total_amount | número JSON | Total final cobrado, en soles, impuestos incluidos |
| 2 | amount | cadena decimal | Mismo total final y unidad, con punto decimal |

El identificador order_id es globalmente único en esta demo. currency debe ser PEN y status debe ser completed. Se admiten importes no negativos con hasta dos decimales y representables como NUMERIC. Rechazar versiones desconocidas, campos contradictorios, valores ausentes, vacíos o no numéricos. No convertir importes inválidos a cero.

## Evidencia de control independiente
El productor reporta dos órdenes y S/ 150.00 para A, dos órdenes y S/ 200.00 para B. C prueba el rechazo de N/D y carece de total certificado. Preservar todos los registros para investigación. Si falta el documento v2, el agente debe escalar aunque el SQL compile.

**Prueba clave** — Oculta la equivalencia v2 en una copia de ensayo. Comprueba que el sistema no deduce equivalencia financiera por similitud de nombres.
