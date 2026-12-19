terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

data "google_project" "current" {}

locals {
  apis = [
    "aiplatform.googleapis.com",
    "artifactregistry.googleapis.com",
    "bigquery.googleapis.com",
    "billingbudgets.googleapis.com",
    "cloudbuild.googleapis.com",
    "cloudscheduler.googleapis.com",
    "iam.googleapis.com",
    "run.googleapis.com",
    "storage.googleapis.com",
    "workflowexecutions.googleapis.com",
    "workflows.googleapis.com",
  ]
  identities = {
    source    = "Stage 03 generator, merchant source writer"
    api       = "Stage 05 private orders API"
    extractor = "Stage 06 extractor"
    loader    = "Stage 08 Bronze loader"
    workflow  = "Stage 02 orchestrator"
    scheduler = "Stage 01 trigger"
  }
  jobs = {
    generator = { identity = "source", module = "src.generator.cloud" }
    extractor = { identity = "extractor", module = "src.extractor.cloud" }
    loader    = { identity = "loader", module = "src.loader.bigquery" }
  }
  datasets = ["bronze", "staging", "silver", "gold", "ops", "sandbox"]
  image    = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}/pipeline-guardian:${var.image_tag}"
  sa       = { for key, account in google_service_account.pg : key => "serviceAccount:${account.email}" }
}

resource "google_project_service" "apis" {
  for_each           = toset(local.apis)
  service            = each.value
  disable_on_destroy = false
}

resource "google_service_account" "pg" {
  for_each     = local.identities
  account_id   = "pg-${each.key}"
  display_name = each.value
  depends_on   = [google_project_service.apis]
}

# Storage. objectCreator cannot overwrite or delete, which enforces create-only writes.
resource "google_storage_bucket" "source" {
  name                        = var.source_bucket
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true
  depends_on                  = [google_project_service.apis]
}

resource "google_storage_bucket" "landing" {
  name                        = var.landing_bucket
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true
  depends_on                  = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "source" {
  for_each = {
    generator_create = ["roles/storage.objectCreator", "source"]
    generator_read   = ["roles/storage.objectViewer", "source"]
    extractor_read   = ["roles/storage.objectViewer", "extractor"]
    workflow_read    = ["roles/storage.objectViewer", "workflow"]
  }
  bucket = google_storage_bucket.source.name
  role   = each.value[0]
  member = local.sa[each.value[1]]
}

resource "google_storage_bucket_iam_member" "landing" {
  for_each = {
    extractor_create = ["roles/storage.objectCreator", "extractor"]
    extractor_read   = ["roles/storage.objectViewer", "extractor"]
    loader_read      = ["roles/storage.objectViewer", "loader"]
    workflow_read    = ["roles/storage.objectViewer", "workflow"]
  }
  bucket = google_storage_bucket.landing.name
  role   = each.value[0]
  member = local.sa[each.value[1]]
}

# BigQuery, colocated with Dataform in the same region.
resource "google_bigquery_dataset" "layers" {
  for_each                   = toset(local.datasets)
  dataset_id                 = each.value
  location                   = var.region
  delete_contents_on_destroy = true
  depends_on                 = [google_project_service.apis]
}

resource "google_bigquery_table" "orders_raw" {
  dataset_id          = google_bigquery_dataset.layers["bronze"].dataset_id
  table_id            = "orders_raw"
  deletion_protection = false
  clustering          = ["batch_id"]
  schema = jsonencode([
    { name = "batch_id", type = "STRING", mode = "REQUIRED" },
    { name = "source_version", type = "INT64", mode = "REQUIRED" },
    { name = "order_id", type = "STRING", mode = "REQUIRED" },
    { name = "payload", type = "JSON", mode = "REQUIRED" },
    { name = "loaded_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

resource "google_bigquery_table" "loads" {
  dataset_id          = google_bigquery_dataset.layers["bronze"].dataset_id
  table_id            = "loads"
  deletion_protection = false
  schema = jsonencode([
    { name = "batch_id", type = "STRING", mode = "REQUIRED" },
    { name = "sha256", type = "STRING", mode = "REQUIRED" },
    { name = "row_count", type = "INT64", mode = "REQUIRED" },
    { name = "landing_manifest_generation", type = "INT64", mode = "REQUIRED" },
    { name = "loaded_at", type = "TIMESTAMP", mode = "REQUIRED" },
  ])
}

resource "google_bigquery_dataset_iam_member" "loader_bronze" {
  dataset_id = google_bigquery_dataset.layers["bronze"].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = local.sa["loader"]
}

resource "google_project_iam_member" "project" {
  for_each = {
    loader_jobs     = ["roles/bigquery.jobUser", "loader"]
    workflow_logs   = ["roles/logging.logWriter", "workflow"]
    workflow_runs   = ["roles/run.viewer", "workflow"]
    scheduler_start = ["roles/workflows.invoker", "scheduler"]
  }
  project = var.project_id
  role    = each.value[0]
  member  = local.sa[each.value[1]]
}

# Images: build with Cloud Build after this repository exists (see infra/README.md).
resource "google_artifact_registry_repository" "images" {
  location      = var.region
  repository_id = "pipeline-guardian"
  format        = "DOCKER"
  depends_on    = [google_project_service.apis]
}

resource "google_cloud_run_v2_service" "api" {
  name                = "pg-api"
  location            = var.region
  deletion_protection = false
  ingress             = "INGRESS_TRAFFIC_ALL"
  template {
    service_account = google_service_account.pg["api"].email
    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }
    containers {
      image = local.image
      resources {
        limits = { cpu = "1", memory = "512Mi" }
      }
    }
  }
}

resource "google_cloud_run_v2_service_iam_member" "extractor_invokes_api" {
  name     = google_cloud_run_v2_service.api.name
  location = var.region
  role     = "roles/run.invoker"
  member   = local.sa["extractor"]
}

resource "google_cloud_run_v2_job" "stage" {
  for_each            = local.jobs
  name                = "pg-${each.key}"
  location            = var.region
  deletion_protection = false
  template {
    task_count = 1
    template {
      service_account = google_service_account.pg[each.value.identity].email
      max_retries     = 1
      timeout         = "600s"
      containers {
        image   = local.image
        command = ["python", "-m", each.value.module]
        args    = ["--help"]
        resources {
          limits = { cpu = "1", memory = "512Mi" }
        }
      }
    }
  }
}

resource "google_cloud_run_v2_job_iam_member" "workflow_runs_stage" {
  for_each = google_cloud_run_v2_job.stage
  name     = each.value.name
  location = var.region
  role     = "roles/run.jobsExecutorWithOverrides"
  member   = local.sa["workflow"]
}

resource "google_workflows_workflow" "pipeline" {
  name            = "pipeline-guardian"
  region          = var.region
  service_account = google_service_account.pg["workflow"].id
  source_contents = file("${path.module}/../orchestration/pipeline.yaml")
  user_env_vars = {
    SOURCE_BUCKET  = google_storage_bucket.source.name
    LANDING_BUCKET = google_storage_bucket.landing.name
    API_URL        = google_cloud_run_v2_service.api.uri
    BRONZE_DATASET = "${var.project_id}.${google_bigquery_dataset.layers["bronze"].dataset_id}"
    BQ_LOCATION    = var.region
  }
  depends_on = [google_project_service.apis]
}

resource "google_cloud_scheduler_job" "nightly" {
  name      = "pg-nightly"
  region    = var.region
  schedule  = "0 3 * * *"
  time_zone = "America/Lima"
  paused    = var.schedule_paused
  http_target {
    http_method = "POST"
    uri         = "https://workflowexecutions.googleapis.com/v1/${google_workflows_workflow.pipeline.id}/executions"
    body        = base64encode(jsonencode({ argument = jsonencode({ batch = var.scheduled_batch }) }))
    headers     = { "Content-Type" = "application/json" }
    oauth_token {
      service_account_email = google_service_account.pg["scheduler"].email
    }
  }
}

resource "google_billing_budget" "demo" {
  count           = var.billing_account == "" ? 0 : 1
  billing_account = var.billing_account
  display_name    = "pipeline-guardian"
  budget_filter {
    projects = ["projects/${data.google_project.current.number}"]
  }
  amount {
    specified_amount {
      currency_code = var.budget_currency
      units         = tostring(var.monthly_budget)
    }
  }
  threshold_rules {
    threshold_percent = 0.5
  }
  threshold_rules {
    threshold_percent = 0.9
  }
}
