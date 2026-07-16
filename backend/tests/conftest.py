import os

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["OPENMETADATA_MOCK_MODE"] = "true"
os.environ["MOCK_AUTH_ENABLED"] = "true"
os.environ["LOCAL_AUTH_ENABLED"] = "false"
