from datasets import load_dataset
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
import os

REGION = os.environ["AWS_REGION"]
TABLE_BUCKET_ARN = os.environ["TABLE_BUCKET_ARN"]

ICEBERG_PACKAGES = (
    "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.4.1,"
    "software.amazon.awssdk:bundle:2.20.160,"
    "software.amazon.awssdk:url-connection-client:2.20.160"
)


def make_spark():
    return (
        SparkSession.builder
        .config("spark.jars.packages", ICEBERG_PACKAGES)
        .config("spark.sql.catalog.s3tables", "org.apache.iceberg.spark.SparkCatalog")
        .config("spark.sql.catalog.s3tables.type", "rest")
        .config(
            "spark.sql.catalog.s3tables.uri",
            f"https://s3tables.{REGION}.amazonaws.com/iceberg",
        )
        .config("spark.sql.catalog.s3tables.warehouse", TABLE_BUCKET_ARN)
        .config("spark.sql.catalog.s3tables.rest.sigv4-enabled", "true")
        .config("spark.sql.catalog.s3tables.rest.signing-name", "s3tables")
        .config("spark.sql.catalog.s3tables.rest.signing-region", REGION)
        .config("spark.sql.catalog.s3tables.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
        .getOrCreate()
    )


def main():
    spark = make_spark()

    # Extract the source dataset from Hugging Face.
    hf_data = load_dataset("AbhayBhan/SalesData", split="train")
    pandas_df = hf_data.to_pandas()
    source_df = spark.createDataFrame(pandas_df)

    # Inspect the raw data before applying any transformations.
    print("Raw source schema:")
    source_df.printSchema()
    print("Raw source sample:")
    source_df.show(10, truncate=False)

    # Make column names lowercase and replace spaces with underscores.
    pandas_df.columns = [column.lower().replace(" ", "_") for column in pandas_df.columns]

    # Keep the first column when normalized column names are duplicated.
    pandas_df = pandas_df.loc[:, ~pandas_df.columns.duplicated()]
    cleaned_df = spark.createDataFrame(pandas_df)

    # Remove rows with a missing or blank invoice ID.
    before_filter_count = cleaned_df.count()
    cleaned_df = cleaned_df.filter(
        F.col("invoice_id").isNotNull() & (F.trim(F.col("invoice_id")) != "")
    )
    removed_invoice_rows = before_filter_count - cleaned_df.count()
    print(f"Rows removed for missing invoice_id: {removed_invoice_rows}")

    print("Cleaned data sample:")
    cleaned_df.show(10, truncate=False)

    # Prepare the sales and payments datasets for inspection.
    sales_df = cleaned_df.select(
        "invoice_id",
        "branch",
        "city",
        "product_line",
        "date",
        "quantity",
        "unit_price",
        "total",
        F.col("gross_income").alias("profit"),
    )

    payments_df = cleaned_df.select(
        "invoice_id",
        "date",
        F.col("payment").alias("payment_method"),
        "total",
    )

    # Review schemas and sample rows before deciding what to clean or load.
    print("Sales dataset:")
    sales_df.printSchema()
    sales_df.show(10, truncate=False)

    print("Payments dataset:")
    payments_df.printSchema()
    payments_df.show(10, truncate=False)

    # Report row counts, duplicate invoice IDs, and null counts.
    for name, dataframe in [("sales", sales_df), ("payments", payments_df)]:
        print(f"{name} rows: {dataframe.count()}")
        print(f"{name} duplicate invoice IDs: {dataframe.count() - dataframe.dropDuplicates(['invoice_id']).count()}")

        null_counts = dataframe.select(
            *[
                F.sum(F.col(column).isNull().cast("int")).alias(column)
                for column in dataframe.columns
            ]
        )
        print(f"{name} null counts:")
        null_counts.show(truncate=False)

    # Create the Iceberg tables with regular DDL, then append the DataFrames.
    spark.sql("""
        CREATE TABLE IF NOT EXISTS s3tables.sales.sales (
            invoice_id STRING,
            branch STRING,
            city STRING,
            product_line STRING,
            date STRING,
            quantity BIGINT,
            unit_price DOUBLE,
            total DOUBLE,
            profit DOUBLE
        ) USING iceberg
    """)
    spark.sql("""
        CREATE TABLE IF NOT EXISTS s3tables.payments.payments (
            invoice_id STRING,
            date STRING,
            payment_method STRING,
            total DOUBLE
        ) USING iceberg
    """)

    sales_df.writeTo("s3tables.sales.sales").append()
    payments_df.writeTo("s3tables.payments.payments").append()

    spark.stop()


if __name__ == "__main__":
    main()
