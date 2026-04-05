import json
import boto3
from botocore.client import Config
from kafka import KafkaProducer
from datetime import datetime

# ── CONFIG ──
KAFKA_BROKER = "kafka:9092"
TOPIC = "user-recommendations"
dt = datetime.now().strftime("%Y-%m-%d")

# ── LIRE DEPUIS MINIO ──
s3 = boto3.client(
    "s3",
    endpoint_url="http://minio:9000",
    aws_access_key_id="minioadmin",
    aws_secret_access_key="minioadmin",
    config=Config(signature_version="s3v4")
)

print(f"\n📨 Reading recommendations from MinIO...\n")

try:
    response = s3.get_object(
        Bucket="sportiq-recommendations",
        Key=f"dt={dt}/recommendations.json"
    )
    content = response["Body"].read().decode("utf-8")
except Exception as e:
    print(f"❌ Error reading from MinIO: {e}")
    exit(1)

# ── PUBLIER DANS KAFKA ──
producer = KafkaProducer(
    bootstrap_servers=KAFKA_BROKER,
    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    key_serializer=lambda k: k.encode("utf-8")
)

print(f"📨 Publishing to Kafka topic: {TOPIC}\n")

for line in content.strip().split("\n"):
    if not line:
        continue
    reco = json.loads(line)
    producer.send(TOPIC, key=reco["userId"], value=reco)
    print(f"✅ Published: {reco['userId']} → {reco['recommendation']} ({reco['confidence']*100:.0f}%)")

producer.flush()
producer.close()
print(f"\n📨 Done — all recommendations published to Kafka!\n")