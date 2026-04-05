import json
import os
import redis
from kafka import KafkaConsumer
from dotenv import load_dotenv

load_dotenv()

# ── CONFIG ──
KAFKA_BROKER = os.getenv("KAFKA_BROKER", "kafka:9092")
TOPIC        = os.getenv("KAFKA_TOPIC", "user-recommendations")
REDIS_HOST   = os.getenv("REDIS_HOST", "redis")
REDIS_PORT   = int(os.getenv("REDIS_PORT", 6379))
GROUP_ID     = os.getenv("KAFKA_GROUP_ID", "web-results-service-2")
# Set to 0 or -1 for indefinite listening; positive value (ms) for batch mode
CONSUMER_TIMEOUT = int(os.getenv("KAFKA_CONSUMER_TIMEOUT_MS", -1))

# ── CONNECTIONS ──
print("\n🔄 Starting Kafka Consumer → Redis\n")

r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

consumer_kwargs = {
    "bootstrap_servers": KAFKA_BROKER,
    "value_deserializer": lambda v: json.loads(v.decode("utf-8")),
    "auto_offset_reset": "earliest",
    "group_id": GROUP_ID,
    "api_version": (2, 6, 0)
}
# Only set timeout if it's a positive value (batch mode)
if CONSUMER_TIMEOUT > 0:
    consumer_kwargs["consumer_timeout_ms"] = CONSUMER_TIMEOUT

import time
consumer = None
for attempt in range(30):
    try:
        consumer = KafkaConsumer(TOPIC, **consumer_kwargs)
        print("✅ Connected to Kafka (consumer)")
        break
    except Exception as e:
        print(f"⏳ Kafka not ready ({attempt+1}/30): {e}")
        time.sleep(2)

if not consumer:
    print("❌ Could not connect to Kafka")
    exit(1)
# ── CONSUME AND STORE IN REDIS ──
count = 0
for message in consumer:
    reco = message.value
    user_id = reco.get("userId")

    # Store in Redis
    r.set(f"recommendation:{user_id}", json.dumps(reco))

    print(f"✅ Redis ← {user_id} → {reco['recommendation']} ({reco['confidence']*100:.0f}%)")
    count += 1

consumer.close()
print(f"\n✅ Done — {count} recommendations stored in Redis!\n")