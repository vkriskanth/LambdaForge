# Step 0: the hello function in Python and Rust.
# State is local to this folder and ignored by git.

terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "sandbox_account_id" {
  type        = string
  description = "The only account this stack may touch. Set by scripts/forge.py from .env."
}

variable "region" {
  type = string
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.sandbox_account_id]

  default_tags {
    tags = {
      Project = "lambda-forge"
      Stack   = "foundation"
    }
  }
}

locals {
  build_dir = "${path.module}/../../../build"
}

module "hello_python" {
  source       = "../../modules/lambda-function"
  name         = "forge-hello-python"
  runtime      = "python3.14"
  handler      = "hello.handler.handler"
  package_path = "${local.build_dir}/hello-python.zip"
}

module "hello_rust" {
  source       = "../../modules/lambda-function"
  name         = "forge-hello-rust"
  runtime      = "provided.al2023"
  handler      = "bootstrap"
  package_path = "${local.build_dir}/hello-rust.zip"
}

output "functions" {
  description = "Read by scripts/forge.py to move the live aliases."
  value = {
    python = { name = module.hello_python.name, version = module.hello_python.version }
    rust   = { name = module.hello_rust.name, version = module.hello_rust.version }
  }
}
