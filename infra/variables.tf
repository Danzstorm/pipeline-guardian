variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "source_bucket" {
  type        = string
  description = "Private bucket of the merchant (stage 04)."
}

variable "landing_bucket" {
  type        = string
  description = "Landing bucket for verified extractions (stage 07)."
}

variable "image_tag" {
  type    = string
  default = "latest"
}

variable "scheduled_batch" {
  type    = string
  default = "A"
  validation {
    condition     = contains(["A", "B", "C"], var.scheduled_batch)
    error_message = "scheduled_batch must be A, B or C."
  }
}

variable "schedule_paused" {
  type        = bool
  default     = true
  description = "Keep the 03:00 trigger paused until the pipeline is verified by hand."
}

variable "billing_account" {
  type        = string
  default     = ""
  description = "Billing account ID. Empty skips the budget alert."
}

variable "monthly_budget" {
  type    = number
  default = 10
}

variable "budget_currency" {
  type    = string
  default = "USD"
}
