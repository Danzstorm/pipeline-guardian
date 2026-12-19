# Infraestructura por implementar
Usa Terraform con variables de proyecto, región y nombres de buckets. Configura dos buckets privados, datasets bronze, staging, silver, gold, ops y sandbox, repositorio Dataform, Artifact Registry, Cloud Run, Workflows, Scheduler, Secret Manager y federación de GitHub. Separa identidades de origen, extracción, carga, transformación, diagnóstico, validación y publicación. El agente carece de permisos de escritura sobre ventas. Describe aprovisionamiento inicial, límites de gasto y limpieza. No incluyas estado ni secretos en Git.

## Estado actual: fases 01 a 08
`main.tf` crea APIs, dos buckets privados, los seis datasets, `bronze.orders_raw` y `bronze.loads`, Artifact Registry, la API privada `pg-api`, los jobs `pg-generator`, `pg-extractor` y `pg-loader` (una sola imagen, distinto módulo), Workflows con `orchestration/pipeline.yaml`, Scheduler pausado y un presupuesto opcional. Cada fase tiene su propia cuenta de servicio. `roles/storage.objectCreator` no permite sobrescribir ni borrar, así que IAM refuerza las escrituras create-only. Faltan Dataform, Secret Manager, federación de GitHub y las identidades de transformación, diagnóstico, validación y publicación (entregas 3 a 5).

## Aprovisionamiento en PowerShell
Requiere `gcloud auth application-default login` y permisos de propietario del proyecto. Copia `terraform.tfvars.example` a `terraform.tfvars` y ajusta nombres de buckets.

```powershell
cd infra
terraform init
terraform apply -target="google_artifact_registry_repository.images"
gcloud builds submit .. --tag "$(terraform output -raw image)" --region us-central1
terraform apply
gcloud workflows run pipeline-guardian --location us-central1 --data '{\"batch\":\"A\"}'
```

Verifica después `SELECT batch_id, COUNT(*) FROM bronze.orders_raw GROUP BY 1`. Repite A y B: deben quedar cuatro pedidos. Activa el disparo de 03:00 con `schedule_paused = false` solo tras ese ensayo.

## Gasto y limpieza
Con mínimo cero instancias y Scheduler pausado, el coste en reposo es almacenamiento de imágenes y datos de demo. Define `billing_account` para crear una alerta al 50 % y 90 % de `monthly_budget`; una alerta no corta el gasto. Para borrar todo: `terraform destroy`. Los buckets y datasets usan `force_destroy` y `delete_contents_on_destroy`, de modo que se eliminan con sus datos.
