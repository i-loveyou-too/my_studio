"""The API only answers known hosts; the end-to-end test talks to it as `testserver`."""
import os

os.environ.setdefault("NYANG_ALLOWED_HOSTS", "testserver")
