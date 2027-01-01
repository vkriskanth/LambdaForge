variable "name" {
  type        = string
  description = "Function name."
}

variable "runtime" {
  type        = string
  description = "Lambda runtime, such as python3.14 or provided.al2023."
}

variable "handler" {
  type        = string
  description = "Entry point. Rust functions use \"bootstrap\"."
}

variable "package_path" {
  type        = string
  description = "Path to the deployment zip."
}

variable "architecture" {
  type    = string
  default = "arm64"
}

variable "memory_mb" {
  type    = number
  default = 128
}

variable "timeout_seconds" {
  type    = number
  default = 5
}

variable "log_retention_days" {
  type    = number
  default = 7
}
