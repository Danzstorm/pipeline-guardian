# Pipeline Guardian · Agentic DataOps para DevFest Lima
Abre en Codex esta carpeta completa, donde están AGENTS.md y README.md. Copia el contenido de [prompts/00-INICIO.md](prompts/00-INICIO.md) como primer mensaje. Sigue [prompts/FASES.md](prompts/FASES.md) para las entregas siguientes. No necesitas configurar Google Cloud para la primera.

## Prueba local con Python 3.12
Desde la raíz crea un entorno con `python -m venv .venv`. En PowerShell actívalo con `.venv\Scripts\Activate.ps1`. En Bash usa `source .venv/bin/activate`.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Abre http://127.0.0.1:8000/docs para probar la API. En una segunda terminal, activa el mismo entorno desde la raíz y ejecuta lo siguiente.

```sh
python -m src.extractor.local B --fail-first
python -m src.ingestion.local B
python -m src.extractor.local B
python -m src.ingestion.local B
python demo/comprobar.py
python demo/votar.py esquema
```

El extractor escribe dos pedidos en `local-data/B/orders.ndjson`. El cargador devuelve un manifiesto JSON con lote, SHA-256 y número de filas, y registra el manifiesto y los pedidos en una sola transacción de `local-data/bronze.sqlite3`. La segunda carga devuelve `already_loaded` sin insertar pedidos. Para cargar A o C, sustituye B por el lote correspondiente en ambos comandos. También puedes indicar el archivo explícitamente: `python -m src.ingestion.local C demo/fixtures/C.ndjson`.

Antes de publicar el archivo, el extractor consulta `/manifest` y compara el conteo del productor con todos los pedidos recibidos. El manifiesto local de demostración está en `demo/fixtures/manifests.json`, separado de las páginas y del manifiesto calculado después por Bronze; si falta o el conteo no coincide, la extracción falla sin escribir un archivo nuevo. Al repetir un lote, un archivo anterior válido se conserva si el nuevo intento falla: ejecuta la carga solo si la extracción actual terminó correctamente. El manifiesto de la demo es estático y no sustituye un manifiesto inmutable y autenticado de producción.

Bronze conserva incluso el importe `N/D` de C para investigar el rechazo posterior. El simulador todavía lee los archivos originales en `demo/fixtures` de forma independiente: el total esperado de A y B es S/ 350 y C permanece bloqueado. La integración entre Bronze y los controles se hará en las siguientes entregas.

## Mapa del repositorio
- [Arquitectura de 12 fases](docs/01-arquitectura.md) y [contrato](contracts/02-contrato.md).
- [Ingesta](docs/03-ingesta.md), [Dataform](docs/04-dataform.md), [agente](docs/05-agente.md) y [GitHub](docs/06-github.md).
- [Guion de 30 diapositivas](docs/07-demo.md). Para sus comandos cambia primero a la carpeta demo.
- [Estado comprobado](ESTADO.md). La configuración de nube en .env.example es una plantilla. No se carga automáticamente.

La API incluye fallos de ensayo y carece de autenticación. Úsala solo en localhost. El flujo CI incluido ejecuta pruebas locales en GitHub cuando se suba el repositorio con Actions habilitado.
