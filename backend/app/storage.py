import os
from pathlib import Path


class LocalStorage:
    def __init__(self, root=None):
        self.root = Path(root or os.getenv("LOCAL_STORAGE_DIR", "./storage")).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key, content):
        destination = self.root / key
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        return key

    def get(self, key):
        return (self.root / key).read_bytes()

    def delete(self, key):
        path = self.root / key
        if path.exists():
            path.unlink()


class S3Storage:
    def __init__(self, bucket):
        import boto3

        self.bucket = bucket
        self.client = boto3.client("s3", region_name=os.getenv("AWS_REGION", "us-east-1"))

    def put(self, key, content):
        self.client.put_object(Bucket=self.bucket, Key=key, Body=content)
        return key

    def get(self, key):
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def delete(self, key):
        self.client.delete_object(Bucket=self.bucket, Key=key)


def storage_backend():
    bucket = os.getenv("S3_BUCKET")
    return S3Storage(bucket) if bucket else LocalStorage()
