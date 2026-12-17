# S3 Tables Iceberg ETL POC

A small learning project that provisions an Amazon S3 Tables table bucket with Terraform, then uses PySpark and Apache Iceberg to load a public supermarket sales dataset from Hugging Face into two namespaces.

## What this project creates

- One S3 Tables table bucket: `hf-supermarket-sales-poc`
- Two namespaces: `sales` and `payments`
- Two Iceberg tables: `sales.sales` and `payments.payments`
- A local Docker environment with PySpark and JupyterLab

The `sales` table contains sales fields and the dataset's `gross_income` renamed to `profit`. The `payments` table contains invoice, date, payment method, and total fields. Both tables are derived from the same Hugging Face dataset.

## Project structure

```text
.
├── Dockerfile
├── docker-compose.yml
├── notebooks/                 # Local Jupyter notebooks
├── scripts/
│   └── etl_sales_payments.py  # Extract, inspect, transform, and load
└── terraform/
    ├── main.tf                # Table bucket and namespaces
    └── .terraform.lock.hcl    # Locked AWS provider version
```

## Prerequisites

- Docker Desktop with Docker Compose
- Terraform
- An AWS account and credentials with permissions for S3 Tables, Glue catalog integration, and the Athena query-results S3 bucket
- An AWS Region that supports S3 Tables; this project currently uses `eu-west-1`

## Configure local settings

Create a `.env` file in the project root. Do not commit it or share its secrets.

```env
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_REGION=eu-west-1
TABLE_BUCKET_ARN=arn:aws:s3tables:eu-west-1:ACCOUNT_ID:bucket/hf-supermarket-sales-poc
```

Docker Compose passes `.env` into the Spark container. Terraform does not load `.env` itself, so load its values into the current PowerShell session before running Terraform:

```powershell
Get-Content .env | Where-Object { $_ -match '^\s*[^#].+=' } | ForEach-Object {
  $name, $value = $_ -split '=', 2
  Set-Item "Env:$name" $value
}
```

The bucket ARN is available after Terraform creates the bucket:

```powershell
cd terraform
terraform output table_bucket_arn
```

Copy that ARN into `TABLE_BUCKET_ARN` in the root `.env`, then restart the Compose service so the container receives the updated value.

## Provision AWS resources

From the project root, load `.env` as shown above, then run:

```powershell
cd terraform
terraform init
terraform plan
terraform apply
```

Review the plan before confirming `apply`. Terraform creates the table bucket and the two namespaces; the Python script creates and writes the Iceberg tables.

## Enable Athena discovery

S3 Tables must be integrated with AWS Glue Data Catalog in the same Region before Athena can discover the bucket. The integration creates the `s3tablescatalog` catalog. In Athena, select the child catalog `s3tablescatalog/hf-supermarket-sales-poc`; its `sales` and `payments` namespaces appear as databases.

Athena also requires an S3 query-results location. Use a regular S3 bucket for query results; this is separate from the S3 Tables bucket that stores the Iceberg tables.

## Start the local Spark environment

From the project root:

```powershell
docker compose up --build -d
```

Open JupyterLab at `http://localhost:8888`. To run the ETL script from PowerShell:

```powershell
docker compose exec spark-iceberg python /home/work/scripts/etl_sales_payments.py
```

The script downloads `AbhayBhan/SalesData` from Hugging Face, displays a raw sample, normalizes column names to lowercase with spaces replaced by underscores, removes duplicate normalized columns (keeping the first), and removes rows with a missing or blank `invoice_id`. It then previews the sales and payments DataFrames and reports row, duplicate-invoice, and null counts before writing to Iceberg.

The script creates each table with `CREATE TABLE IF NOT EXISTS`, then appends rows. It is intended for a one-time POC load: running it again appends duplicate records. Do not rerun it on populated tables unless you first decide on a repeatable load strategy.

## Query the tables in Athena

With the Athena catalog set to `s3tablescatalog/hf-supermarket-sales-poc`, query the tables using the matching database:

```sql
SELECT * FROM sales LIMIT 10;
SELECT * FROM payments LIMIT 10;
```

## Clean up AWS resources

Deleting the tables permanently deletes their data. Delete both tables first in Athena or the S3 Tables console. Then, from `terraform/`, run:

```powershell
terraform destroy
```

Review the destroy plan before confirming. Delete the Athena query-results objects and regular S3 bucket separately if you created that bucket only for this project. Athena itself is serverless; leaving the console unused does not create a running service to shut down.

## Security and generated files

`.env`, Terraform state, Terraform's downloaded provider directory, and plan files are local-only and are listed in `.gitignore`. Never commit AWS access keys or Terraform state files.
