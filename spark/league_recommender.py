from pyspark.sql import SparkSession
from pyspark.sql.functions import col, when
from pyspark.ml.feature import VectorAssembler
from pyspark.ml.classification import LogisticRegression
import json
import boto3
from botocore.client import Config
from datetime import datetime

# ── INIT SPARK avec MinIO ──
spark = SparkSession.builder \
    .appName("LeagueRecommender") \
    .config("spark.hadoop.fs.s3a.endpoint", "http://minio:9000") \
    .config("spark.hadoop.fs.s3a.access.key", "minioadmin") \
    .config("spark.hadoop.fs.s3a.secret.key", "minioadmin") \
    .config("spark.hadoop.fs.s3a.path.style.access", "true") \
    .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem") \
    .config("spark.hadoop.fs.s3a.aws.credentials.provider", "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider") \
    .getOrCreate()

spark.sparkContext.setLogLevel("WARN")
print("\n⚡ League Recommender — Starting...\n")

# ── READ FROM MINIO ──
try:
    df = spark.read.json("s3a://sportiq-staging/*/*")
    count = df.count()
    print(f"✅ Loaded {count} events from MinIO")
    if count == 0:
        print("❌ No data in MinIO")
        spark.stop()
        exit(1)
    df.show(5, truncate=False)
except Exception as e:
    print(f"❌ Error reading from MinIO: {e}")
    spark.stop()
    exit(1)

# ── FEATURE ENGINEERING ──
df = df.filter(col("leagueCandidate").isNotNull()) \
       .filter(col("userId").isNotNull())

df = df.withColumn("label",
    when(col("leagueCandidate") == "Premier League", 0.0)
    .when(col("leagueCandidate") == "La Liga", 1.0)
    .when(col("leagueCandidate") == "Ligue 1", 2.0)
    .otherwise(0.0)
)

df = df.withColumn("action_encoded",
    when(col("action") == "favourite", 2.0)
    .when(col("action") == "view", 1.0)
    .otherwise(0.0)
)

assembler = VectorAssembler(
    inputCols=["action_encoded", "label"],
    outputCol="features",
    handleInvalid="skip"
)

df_features = assembler.transform(df)
print(f"✅ Features assembled — {df_features.count()} rows")

# ── TRAIN MODEL ──
lr = LogisticRegression(featuresCol="features", labelCol="label", maxIter=10)
model = lr.fit(df_features)
print("✅ Model trained successfully")

# ── PREDICTIONS ──
predictions = model.transform(df_features)
league_map = {0.0: "Premier League", 1.0: "La Liga", 2.0: "Ligue 1"}
dt = datetime.now().strftime("%Y-%m-%d")

results = predictions.select("userId", "prediction") \
    .groupBy("userId") \
    .agg({"prediction": "avg"}) \
    .withColumnRenamed("avg(prediction)", "avg_prediction")

recommendations = []
for row in results.collect():
    pred = round(row["avg_prediction"])
    league = league_map.get(float(pred), "Premier League")
    recommendations.append({
        "userId":         row["userId"],
        "recommendation": league,
        "confidence":     round(0.7 + (pred * 0.1), 2),
        "topFeatures":    ["leagueCandidate", "action", "userId"],
        "dt":             dt
    })

print(f"\n✅ Generated {len(recommendations)} recommendations:")
for r in recommendations:
    print(f"   {r['userId']} → {r['recommendation']} ({r['confidence']*100:.0f}%)")

# ── SAVE TO MINIO ──
s3 = boto3.client(
    "s3",
    endpoint_url="http://minio:9000",
    aws_access_key_id="minioadmin",
    aws_secret_access_key="minioadmin",
    config=Config(signature_version="s3v4")
)

content = "\n".join([json.dumps(r) for r in recommendations])
s3.put_object(
    Bucket="sportiq-recommendations",
    Key=f"dt={dt}/recommendations.json",
    Body=content.encode("utf-8")
)

print(f"\n✅ Saved to MinIO: sportiq-recommendations/dt={dt}/recommendations.json")
print("\n⚡ League Recommender — Done!\n")

spark.stop()
