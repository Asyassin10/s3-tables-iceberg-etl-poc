terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}

provider "aws" {}

resource "aws_s3tables_table_bucket" "lakehouse" {
  name = "hf-supermarket-sales-poc"
}

resource "aws_s3tables_namespace" "sales" {
  namespace        = "sales"
  table_bucket_arn = aws_s3tables_table_bucket.lakehouse.arn
}

resource "aws_s3tables_namespace" "payments" {
  namespace        = "payments"
  table_bucket_arn = aws_s3tables_table_bucket.lakehouse.arn
}

output "table_bucket_arn" {
  value = aws_s3tables_table_bucket.lakehouse.arn
}

output "namespace_names" {
  value = [
    aws_s3tables_namespace.sales.namespace,
    aws_s3tables_namespace.payments.namespace,
  ]
}
