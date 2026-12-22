// k6 baseline load test for the ReconVision AI API: 100 virtual users for 1 minute (same workload as the
// Locust test). Run it through run_k6.py, which starts an isolated backend and creates the accounts:
//   python run_k6.py
// or directly against a backend you prepared:
//   k6 run -e BASE_URL=http://127.0.0.1:8002 -e ACCOUNTS=accounts.json load-test.js

import http from "k6/http";
import { check, sleep } from "k6";
import { SharedArray } from "k6/data";

const BASE_URL = (__ENV.BASE_URL || "http://127.0.0.1:8002").replace(/\/+$/, "");
const API = `${BASE_URL}/api/v1`;
// [{ "email", "password", "investigation_id" }], one per virtual user (created by run_k6.py).
const accounts = new SharedArray("accounts", () => JSON.parse(open(__ENV.ACCOUNTS || "accounts.json")));

export const options = {
  vus: Number(__ENV.VUS || 100),
  duration: __ENV.DURATION || "1m",
  summaryTrendStats: ["avg", "min", "med", "max", "p(90)", "p(95)", "p(99)"],
  thresholds: {
    http_req_failed: ["rate<0.01"], // fewer than 1% failed requests
    http_req_duration: ["avg<500", "p(95)<1000"], // average under 500 ms, 95% under 1 s
    checks: ["rate>0.99"],
  },
};

// Weighted like a person using the app: mostly reading, sometimes adding.
const ACTIONS = [
  [4, "GET /dashboard", () => "/dashboard"],
  [4, "GET /investigations", () => "/investigations"],
  [3, "GET /investigations/[id]", (id) => `/investigations/${id}`],
  [3, "GET /investigations/[id]/inputs", (id) => `/investigations/${id}/inputs`],
  [2, "GET /investigations/[id]/discovery", (id) => `/investigations/${id}/discovery`],
  [2, "GET /investigations/[id]/profiles", (id) => `/investigations/${id}/profiles`],
  [2, "GET /auth/me", () => "/auth/me"],
  [1, "GET /investigations/[id]/evidence", (id) => `/investigations/${id}/evidence`],
  [1, "GET /investigations/[id]/correlations", (id) => `/investigations/${id}/correlations`],
  [1, "GET /investigations/[id]/timeline", (id) => `/investigations/${id}/timeline`],
  [1, "GET /investigations/[id]/graph", (id) => `/investigations/${id}/graph`],
  [1, "GET /health", null],
  [1, "POST /investigations", "create"],
  [1, "POST /investigations/[id]/inputs", "username"],
];
const TOTAL_WEIGHT = ACTIONS.reduce((sum, [weight]) => sum + weight, 0);

let token = null; // per virtual user: signed in once, on its first iteration

function signIn(account) {
  const response = http.post(`${API}/auth/login`, JSON.stringify({ email: account.email, password: account.password }), {
    headers: { "Content-Type": "application/json" },
    tags: { name: "POST /auth/login" },
  });
  check(response, { "sign-in succeeded": (r) => r.status === 200 });
  return response.status === 200 ? response.json("access_token") : null;
}

function pick() {
  let roll = Math.random() * TOTAL_WEIGHT;
  for (const action of ACTIONS) {
    roll -= action[0];
    if (roll < 0) return action;
  }
  return ACTIONS[0];
}

export default function () {
  const account = accounts[(__VU - 1) % accounts.length];
  if (!token) {
    token = signIn(account);
    if (!token) {
      sleep(1);
      return;
    }
  }
  const auth = { headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" } };
  const [, name, target] = pick();
  const id = account.investigation_id;
  let response;
  if (target === null) {
    response = http.get(`${BASE_URL}/health`, { tags: { name } });
  } else if (target === "create") {
    response = http.post(`${API}/investigations`, JSON.stringify({ name: `k6 ${Math.floor(Math.random() * 1e9)}` }), { ...auth, tags: { name } });
  } else if (target === "username") {
    const body = { input_type: "USERNAME", input_value: `k6_${Math.floor(Math.random() * 1e12)}` };
    response = http.post(`${API}/investigations/${id}/inputs`, JSON.stringify(body), { ...auth, tags: { name } });
  } else {
    response = http.get(`${API}${target(id)}`, { ...auth, tags: { name } });
  }
  check(response, { "status is 2xx": (r) => r.status >= 200 && r.status < 300 });
  sleep(0.5 + Math.random()); // think time 0.5-1.5 s, like the Locust users
}
