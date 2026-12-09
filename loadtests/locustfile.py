"""Locust load-test script covering login, list instances, launch/terminate, and storage upload.

Pre-creates and authenticates a pool of tenant accounts once at test_start so
steady-state load accurately benchmarks cached/uncached reads, async 202
launches, S3 uploads, and periodic logins.

Run headless example:
  locust -f loadtests/locustfile.py --headless -u 100 -r 20 -t 25s --host http://127.0.0.1:80
"""

import os
import random
import time
import uuid

import requests
from locust import HttpUser, between, events, task

USER_POOL_SIZE = 10
USER_PASSWORD = "load-test-password-123"
SEEDED_ACCOUNTS: list[tuple[str, str]] = []


@events.test_start.add_listener
def seed_load_test_users(environment, **_kwargs) -> None:
    """Create and authenticate a pool of test accounts once before VUs spawn."""
    SEEDED_ACCOUNTS.clear()
    host = (environment.host or "http://127.0.0.1:80").rstrip("/")
    run_id = int(time.time())
    session = requests.Session()
    for idx in range(USER_POOL_SIZE):
        email = f"lt-{run_id}-{idx}@example.com"
        session.post(
            f"{host}/auth/signup",
            json={"email": email, "password": USER_PASSWORD},
            timeout=30,
        )
        login_res = session.post(
            f"{host}/auth/login",
            json={"email": email, "password": USER_PASSWORD},
            timeout=30,
        )
        if login_res.status_code == 200:
            SEEDED_ACCOUNTS.append((email, login_res.json()["access_token"]))


class MiniCloudUser(HttpUser):
    """Simulated tenant exercising login, compute, and object storage APIs."""

    wait_time = between(0.2, 0.6)

    def on_start(self) -> None:
        self.email, token = random.choice(SEEDED_ACCOUNTS)
        self.headers = {"Authorization": f"Bearer {token}"}

    @task(15)
    def list_instances(self) -> None:
        self.client.get("/instances", headers=self.headers, name="GET /instances")

    @task(5)
    def check_quota_and_billing(self) -> None:
        self.client.get("/auth/quota", headers=self.headers, name="GET /auth/quota")

    @task(2)
    def upload_object(self) -> None:
        payload = os.urandom(512)
        self.client.post(
            "/storage/objects",
            headers=self.headers,
            files={"file": ("bench.bin", payload, "application/octet-stream")},
            name="POST /storage/objects",
        )

    @task(1)
    def launch_and_terminate_instance(self) -> None:
        name = f"lt-{uuid.uuid4().hex[:8]}"
        res = self.client.post(
            "/instances",
            headers=self.headers,
            json={"name": name, "instance_type": "small"},
            name="POST /instances",
        )
        if res.status_code == 202:
            inst_id = res.json()["instance_id"]
            self.client.delete(
                f"/instances/{inst_id}",
                headers=self.headers,
                name="DELETE /instances/{id}",
            )

    @task(1)
    def login(self) -> None:
        with self.client.post(
            "/auth/login",
            json={"email": self.email, "password": USER_PASSWORD},
            name="POST /auth/login",
            catch_response=True,
        ) as res:
            if res.status_code == 200:
                self.headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
                res.success()
            else:
                res.failure(f"Login failed: {res.status_code}")
