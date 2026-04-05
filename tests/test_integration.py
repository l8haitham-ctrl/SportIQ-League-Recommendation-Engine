import socket
import pytest
import os
import time
from dotenv import load_dotenv

load_dotenv()

# Services defined in the user's Docker (pipeline stack)
SERVICES = {
    "Redis": (os.getenv("REDIS_HOST", "127.0.0.1"), int(os.getenv("REDIS_PORT", 6379))),
    "Kafka": ("127.0.0.1", 9092),
    "MinIO (API)": ("127.0.0.1", 9000),
    "MinIO (Console)": ("127.0.0.1", 9001),
    "NiFi (UI)": ("127.0.0.1", 8443),
}

def check_port(host, port, timeout=2):
    """Attempt a TCP connection to verify a service is up."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False

@pytest.mark.parametrize("service_name, address", SERVICES.items())
def test_service_connectivity(service_name, address):
    """Verify that each core backend service is reachable on its expected port."""
    host, port = address
    # NiFi can be slow during boot, so we give it a few retries
    if service_name == "NiFi (UI)":
        max_retries = 3
        for i in range(max_retries):
            if check_port(host, port, timeout=3):
                return
            time.sleep(2)
        assert False, f"❌ Service {service_name} is DOWN or not responding on {host}:{port} after retries."
    else:
        assert check_port(host, port), f"❌ Service {service_name} is DOWN or not responding on {host}:{port}"

def test_redis_connection():
    """Verify that we can actually connect to Redis (not just the port)."""
    try:
        import redis
        r = redis.Redis(host=os.getenv("REDIS_HOST", "127.0.0.1"), port=int(os.getenv("REDIS_PORT", 6379)), decode_responses=True)
        assert r.ping(), "Redis ping failed."
    except ImportError:
        pytest.skip("redis-py not installed.")
    except Exception as e:
        pytest.fail(f"Redis connection error: {e}")

def test_minio_read_write():
    """Verify that we can write to and then read from MinIO (sportiq-staging bucket)."""
    try:
        import boto3
        from botocore.config import Config
        
        # Connect to MinIO
        s3 = boto3.client(
            's3',
            endpoint_url=f"http://127.0.0.1:9000",
            aws_access_key_id=os.getenv("MINIO_USER", "sportiq"),
            aws_secret_access_key=os.getenv("MINIO_PASSWORD", "sportiq123"),
            config=Config(signature_version='s3v4'),
            region_name='us-east-1'
        )
        
        test_bucket = "sportiq-staging"
        test_key = "test-object-write-read.txt"
        test_content = "SportIQ-MinIO-Verification-Token"
        
        # 1. Write object
        s3.put_object(Bucket=test_bucket, Key=test_key, Body=test_content)
        
        # 2. Read object
        response = s3.get_object(Bucket=test_bucket, Key=test_key)
        read_content = response['Body'].read().decode('utf-8')
        
        # 3. Cleanup & Verify
        s3.delete_object(Bucket=test_bucket, Key=test_key)
        assert read_content == test_content, f"Read content '{read_content}' did not match written content '{test_content}'"
        
    except ImportError:
        pytest.skip("boto3 not installed.")
    except Exception as e:
        pytest.fail(f"MinIO write/read operation failed: {e}")
