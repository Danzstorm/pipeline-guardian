Agente operativo de diagnóstico (docs/05-agente.md). Gemini con Google ADK decide; `tools.py` aplica en el servidor el presupuesto de llamadas, el de propuestas, el plazo, la equivalencia por contrato y el envío solo del hash validado. Ninguna herramienta publica datos.

```powershell
pip install -r requirements-agent.txt
$env:GOOGLE_GENAI_USE_VERTEXAI='TRUE'; $env:GOOGLE_CLOUD_PROJECT='airflow-pipeline-project'
$env:GOOGLE_CLOUD_LOCATION='global'; $env:MODEL_ID='gemini-3.8-flash'
python -m src.agent --event '{"incident_id":"sales-b-001","batch_id":"B","stage":"ASSERTION","action":"assert_amount_not_null","failed_rows":2}' --output local-data/incident-b.json
```

Requiere el CLI de Dataform y credenciales ADC. Cada validación ejecuta A, B y C en datasets con sufijo `sbx_<hash>` y los borra al terminar.
