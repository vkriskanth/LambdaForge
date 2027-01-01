output "name" {
  value = aws_lambda_function.this.function_name
}

output "version" {
  description = "The version published by the latest apply, which may not be live."
  value       = aws_lambda_function.this.version
}
