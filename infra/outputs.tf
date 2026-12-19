output "api_url" {
  value = google_cloud_run_v2_service.api.uri
}

output "image" {
  value = local.image
}

output "workflow" {
  value = google_workflows_workflow.pipeline.id
}
