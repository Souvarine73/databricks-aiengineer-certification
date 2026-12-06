# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %run ../00_common/config

# COMMAND ----------

from pyspark.sql import functions as F

# Elementos del manual en orden de aparición: ¿qué tipos hay y cuánto texto tiene cada uno?
display(
    spark.table(f"{CATALOG}.{SCHEMA}.doc_elements")
    .where(F.col("path").contains("manual"))
    .select("pos", "type", F.length("content").alias("chars"), F.substring("content", 1, 60).alias("preview"))
    .orderBy("pos")
)

# COMMAND ----------

from pyspark.sql import Window

w = (
    Window.partitionBy("path")          # un contador por documento
    .orderBy("pos")                     # en orden de aparición
    .rowsBetween(Window.unboundedPreceding, Window.currentRow)  # acumulado hasta la fila actual
)

df_sections = (
    spark.table(f"{CATALOG}.{SCHEMA}.doc_elements")
    .withColumn("is_header", F.when(F.col("type") == "section_header", 1).otherwise(0))
    .withColumn("section_id", F.greatest(F.sum("is_header").over(w), F.lit(1)))  # el 0 pasa a 1: título + sección 1 juntos
)

display(
    df_sections.where(F.col("path").contains("manual"))
    .select("pos", "type", "section_id")
    .orderBy("pos")
)

# COMMAND ----------

chunks_section = (
    df_sections
    .groupBy("path", "section_id")
    .agg(F.sort_array(F.collect_list(F.struct("pos", "content"))).alias("items"))  # elementos ordenados por pos
    .withColumn("chunk_text", F.concat_ws("\n\n", F.col("items.content")))          # items.content = array de textos
    .withColumn("chunk_id", F.concat_ws("_", F.md5("path"), F.col("section_id")))   # id estable por documento+sección
    .join(spark.table(f"{CATALOG}.{SCHEMA}.doc_classified").select("path", "doc_type"), "path", "left")
    .select("path", "chunk_id", F.col("section_id").alias("chunk_position"), "doc_type", "chunk_text")
)

chunks_section.write.mode("overwrite").saveAsTable(f"{CATALOG}.{SCHEMA}.chunks_by_section")

display(
    spark.table(f"{CATALOG}.{SCHEMA}.chunks_by_section")
    .select("path", "chunk_position", F.length("chunk_text").alias("chars"), F.substring("chunk_text", 1, 50).alias("preview"))
    .orderBy("path", "chunk_position")
)

# COMMAND ----------

spark.sql(f"ALTER TABLE {CATALOG}.{SCHEMA}.chunks_by_section SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")

# Comprobación: debe aparecer delta.enableChangeDataFeed = true
display(spark.sql(f"SHOW TBLPROPERTIES {CATALOG}.{SCHEMA}.chunks_by_section"))