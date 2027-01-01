import os

# TestClient talks to "testserver"; real runs allow only loopback names.
os.environ.setdefault("NYANG_ALLOWED_HOSTS", "testserver")
os.environ.pop("NYANG_DATA_DIR", None)
