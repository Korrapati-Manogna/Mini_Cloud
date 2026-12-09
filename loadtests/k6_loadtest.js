import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "10s", target: 50 },
    { duration: "20s", target: 100 },
    { duration: "10s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.05"],
    http_req_duration: ["p(95)<500"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:80";

export function setup() {
  const email = `k6-${Date.now()}@example.com`;
  const password = "load-test-password-123";
  http.post(
    `${BASE_URL}/auth/signup`,
    JSON.stringify({ email, password }),
    { headers: { "Content-Type": "application/json" } }
  );
  const loginRes = http.post(
    `${BASE_URL}/auth/login`,
    JSON.stringify({ email, password }),
    { headers: { "Content-Type": "application/json" } }
  );
  return { token: loginRes.json("access_token") };
}

export default function (data) {
  const headers = {
    Authorization: `Bearer ${data.token}`,
    "Content-Type": "application/json",
  };

  const listRes = http.get(`${BASE_URL}/instances`, { headers });
  check(listRes, { "list 200": (r) => r.status === 200 });

  const launchRes = http.post(
    `${BASE_URL}/instances`,
    JSON.stringify({ name: `k6-${__VU}-${__ITER}`, instance_type: "small" }),
    { headers }
  );
  check(launchRes, { "launch 202": (r) => r.status === 202 });
  if (launchRes.status === 202) {
    const instId = launchRes.json("instance_id");
    http.del(`${BASE_URL}/instances/${instId}`, null, { headers });
  }

  const formData = {
    file: http.file("k6-payload", "k6.txt", "text/plain"),
  };
  const uploadRes = http.post(`${BASE_URL}/storage/objects`, formData, {
    headers: { Authorization: `Bearer ${data.token}` },
  });
  check(uploadRes, { "upload 201": (r) => r.status === 201 });

  sleep(0.5);
}
