import json
import redis
from kafka import KafkaConsumer

# ── CONFIG ──
KAFKA_BROKER = "kafka:9092"
TOPIC = "user-recommendations"
REDIS_HOST = "redis"
REDIS_PORT = 6379

# ── CONNEXIONS ──
print("\n🔄 Starting Kafka Consumer → Redis\n")

r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

consumer = KafkaConsumer(
    TOPIC,
    bootstrap_servers=KAFKA_BROKER,
    value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    auto_offset_reset="earliest",
    group_id="web-results-service-2",
    consumer_timeout_ms=10000
)

# ── CONSOMME ET STOCKE DANS REDIS ──
count = 0
for message in consumer:
    reco = message.value
    user_id = reco.get("userId")
    
    # Stocke dans Redis
    r.set(f"recommendation:{user_id}", json.dumps(reco))
    
    print(f"✅ Redis ← {user_id} → {reco['recommendation']} ({reco['confidence']*100:.0f}%)")
    count += 1

consumer.close()
print(f"\n✅ Done — {count} recommendations stored in Redis!\n")