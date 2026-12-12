"""Line-delimited requests from the Vitest suite, isolated from saved demo data."""

import json
import logging
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import _settings

if __name__ == "__main__":
    logging.disable(logging.INFO)
    with tempfile.TemporaryDirectory() as tmp, TestClient(create_app(_settings(Path(tmp)), llm=None)) as client:
        print("ready", flush=True)
        for line in sys.stdin:
            req = json.loads(line)
            response = client.request(req["method"], "/" + req["url"], headers=req["headers"], content=req.get("body"))
            print(json.dumps([response.status_code, response.text]), flush=True)
