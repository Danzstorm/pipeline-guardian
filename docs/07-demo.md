# Agentic DataOps en DevFest Open Lima
## Antes de empezar
Descomprime el ZIP y abre una terminal dentro de demo. Necesitas Python 3.9 o posterior, sin paquetes adicionales. En Windows puedes usar py en lugar de python. Abre fixtures/A.ndjson, B.ndjson y C.ndjson en el editor. Amplía la fuente. Los comandos leen archivos locales y simulan decisiones deterministas. Explica que ADK, Gemini, FastAPI, GitHub y Google Cloud pertenecen al diseño propuesto. La simulación no mide su rendimiento.

## Guion de 60 minutos
- 0 a 5 min, láminas 1 a 5. Ventas espera S/ 350 y ve S/ 150. Recoge dos hipótesis.
- 5 a 8 min, lámina 6. Recorre el mapa en zigzag. Si los controles pasan, ve de 09 a 12.
- 8 a 14 min, láminas 7 a 10. Distingue la programación, la coordinación y la creación de la copia de origen.
- 14 a 20 min, láminas 11 a 14. Sigue B1 en la API, el extractor, el archivo de llegada y Bronze. Abre fixtures/B.ndjson.
- 20 a 28 min, láminas 15 a 18. Revisa nulos, contrato, PR y publicación. Pide al público explicar por qué el agente no escribe en Gold.
- 28 a 32 min, láminas 19 y 20. Compara el trabajo de Codex con el de Gemini y discute qué herramienta consultar.
- 32 a 36 min, láminas 21 y 22. Vota sobre el error 503.
- 36 a 46 min, láminas 23 a 27. Vota sobre el cambio de esquema y concilia A, B y C.
- 46 a 51 min, láminas 28 y 29. Vota sobre la caída del volumen.
- 51 a 60 min, lámina 30. Cierre y preguntas. El QR lleva a LinkedIn.

Para 45 minutos, dedica un minuto a cada una de las doce fases, resume 19 y 20 en dos minutos y reserva cuatro minutos para el cierre.

## Votación presencial
En cada pregunta, pide que muestren uno, dos o tres dedos. Escribe en la terminal la opción mayoritaria y pulsa Enter. El programa compara la respuesta con la política y ejecuta el caso local. No recoge datos de los asistentes.
- Lámina 21. Ejecuta `python votar.py 503` y revela la 22 después del voto.
- Lámina 23. Ejecuta `python votar.py esquema`. Mantén el voto pendiente hasta discutir qué significa amount y luego muestra la 24.
- Lámina 28. Ejecuta `python votar.py volumen`. Tras votar, pasa a la 29.
- Los comandos demo.py de las diapositivas permiten saltar la votación.

## 21 y 22. Reintento, 4 minutos
Ejecuta `python demo.py 503`. La primera respuesta es un 503 simulado. La segunda entrega A. El diccionario usa la clave del pedido para demostrar que repetir la escritura deja dos pedidos por S/ 150. Pregunta qué pasaría si la respuesta se pierde después de escribir. En GCP habría que recuperar el estado del job y verificar el lote antes de reintentar.

## 23 a 27. Cambio de esquema, 10 minutos
Compara A1 y B1 en el editor. Muestra las comillas en amount. El productor confirma que los dos campos incluyen impuestos y usan PEN. Pregunta por qué convertir un nulo a cero ocultaría ventas. Ejecuta `python demo.py esquema`. Lee cada fila de izquierda a derecha. A conserva 150. B pasa de bloqueado a 200. En C2, N/D impide sumar el lote. Vuelve a las láminas 25 y 26 si preguntan por la integración. El script ya contiene las dos reglas. No genera un PR real.

## 28 y 29. Caída del volumen, 4 minutos
Ejecuta `python demo.py volumen`. La caída del 90 % supera el umbral ilustrativo del 50 %. Pide dos hipótesis al público. Comprueba el último cursor y la cantidad de páginas antes de pedir al comercio un cierre certificado. No estimes pedidos faltantes.

## Restauración y contingencia
Cada comando empieza de cero. Si editaste los ejemplos, ejecuta `python generar.py` para regenerar únicamente los tres NDJSON. Si no hay terminal, presenta los resultados impresos en las láminas 22, 27 y 29. 
