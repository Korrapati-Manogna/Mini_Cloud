const ACCESS_KEY = "minicloud_access_token";
const REFRESH_KEY = "minicloud_refresh_token";

let authMode = "login";

const alertBox = document.getElementById("alert-box");
const authSection = document.getElementById("auth-section");
const dashboardSection = document.getElementById("dashboard-section");
const userEmailEl = document.getElementById("user-email");
const logoutBtn = document.getElementById("logout-btn");
const tabLogin = document.getElementById("tab-login");
const tabSignup = document.getElementById("tab-signup");
const authForm = document.getElementById("auth-form");
const authSubmitBtn = document.getElementById("auth-submit-btn");
const launchForm = document.getElementById("launch-form");
const refreshBtn = document.getElementById("refresh-btn");
const instancesBody = document.getElementById("instances-body");

function showAlert(message, type = "ok") {
  alertBox.textContent = message;
  alertBox.className = `alert ${type === "error" ? "alert-error" : "alert-ok"}`;
}

function clearAlert() {
  alertBox.className = "alert hidden";
  alertBox.textContent = "";
}

function getAccessToken() {
  return localStorage.getItem(ACCESS_KEY);
}

function setTokens(tokens) {
  localStorage.setItem(ACCESS_KEY, tokens.access_token);
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
}

function clearTokens() {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

async function apiFetch(path, options = {}, retryOn401 = true) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const token = getAccessToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(path, { ...options, headers });
  if (response.status === 401 && retryOn401 && localStorage.getItem(REFRESH_KEY)) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      return apiFetch(path, options, false);
    }
  }
  return response;
}

async function tryRefreshToken() {
  const refreshToken = localStorage.getItem(REFRESH_KEY);
  if (!refreshToken) return false;
  const res = await fetch("/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!res.ok) {
    clearTokens();
    return false;
  }
  const data = await res.json();
  setTokens(data);
  return true;
}

function setAuthMode(mode) {
  authMode = mode;
  tabLogin.classList.toggle("active", mode === "login");
  tabSignup.classList.toggle("active", mode === "signup");
  authSubmitBtn.textContent = mode === "login" ? "Log In" : "Create Account";
  clearAlert();
}

tabLogin.addEventListener("click", () => setAuthMode("login"));
tabSignup.addEventListener("click", () => setAuthMode("signup"));

authForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const email = document.getElementById("email-input").value.trim();
  const password = document.getElementById("password-input").value;

  if (authMode === "signup") {
    const signupRes = await fetch("/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (!signupRes.ok) {
      const err = await signupRes.json();
      showAlert(err.detail || "Signup failed", "error");
      return;
    }
  }

  const loginRes = await fetch("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const loginData = await loginRes.json();
  if (!loginRes.ok) {
    showAlert(loginData.detail || "Login failed", "error");
    return;
  }

  setTokens(loginData);
  await enterDashboard();
});

logoutBtn.addEventListener("click", () => {
  clearTokens();
  userEmailEl.classList.add("hidden");
  logoutBtn.classList.add("hidden");
  dashboardSection.classList.add("hidden");
  authSection.classList.remove("hidden");
  clearAlert();
});

launchForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const name = document.getElementById("instance-name").value.trim();
  const instance_type = document.getElementById("instance-type").value;
  const image = document.getElementById("instance-image").value;

  const btn = document.getElementById("launch-btn");
  btn.disabled = true;
  btn.textContent = "Launching...";

  try {
    const res = await apiFetch("/instances", {
      method: "POST",
      body: JSON.stringify({ name, instance_type, image }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.detail || "Failed to launch instance", "error");
      return;
    }
    showAlert(`Launched instance "${data.name}" (${data.instance_type})`);
    launchForm.reset();
    await loadInstances();
  } finally {
    btn.disabled = false;
    btn.textContent = "Launch Instance";
  }
});

refreshBtn.addEventListener("click", loadInstances);

async function instanceAction(instanceId, action) {
  clearAlert();
  const method = action === "terminate" ? "DELETE" : "POST";
  const path = action === "terminate" ? `/instances/${instanceId}` : `/instances/${instanceId}/${action}`;
  const res = await apiFetch(path, { method });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    showAlert(err.detail || `Failed to ${action} instance`, "error");
    return;
  }
  showAlert(`Instance ${action} succeeded.`);
  await loadInstances();
}

function renderInstances(items) {
  instancesBody.innerHTML = "";
  if (!items.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 7;
    td.className = "empty";
    td.textContent = "No active instances yet. Launch one above.";
    tr.appendChild(td);
    instancesBody.appendChild(tr);
    return;
  }

  for (const inst of items) {
    const tr = document.createElement("tr");

    const nameTd = document.createElement("td");
    nameTd.textContent = inst.name;

    const typeTd = document.createElement("td");
    typeTd.textContent = inst.instance_type;

    const limitsTd = document.createElement("td");
    limitsTd.textContent = `${inst.cpu_limit} vCPU / ${inst.memory_limit_mb} MB`;

    const imageTd = document.createElement("td");
    imageTd.textContent = inst.image;

    const statusTd = document.createElement("td");
    const pill = document.createElement("span");
    pill.className = `status-pill status-${inst.status}`;
    pill.textContent = inst.status;
    statusTd.appendChild(pill);

    const cidTd = document.createElement("td");
    cidTd.textContent = inst.container_id ? inst.container_id.slice(0, 12) : "-";

    const actionsTd = document.createElement("td");
    if (inst.status === "running") {
      const stopBtn = document.createElement("button");
      stopBtn.className = "btn btn-secondary btn-sm";
      stopBtn.textContent = "Stop";
      stopBtn.addEventListener("click", () => instanceAction(inst.id, "stop"));
      actionsTd.appendChild(stopBtn);
    } else if (inst.status === "stopped") {
      const startBtn = document.createElement("button");
      startBtn.className = "btn btn-secondary btn-sm";
      startBtn.textContent = "Start";
      startBtn.addEventListener("click", () => instanceAction(inst.id, "start"));
      actionsTd.appendChild(startBtn);
    }

    const termBtn = document.createElement("button");
    termBtn.className = "btn btn-danger btn-sm";
    termBtn.textContent = "Terminate";
    termBtn.addEventListener("click", () => instanceAction(inst.id, "terminate"));
    actionsTd.appendChild(termBtn);

    tr.append(nameTd, typeTd, limitsTd, imageTd, statusTd, cidTd, actionsTd);
    instancesBody.appendChild(tr);
  }
}

async function loadInstances() {
  const res = await apiFetch("/instances");
  if (!res.ok) {
    if (res.status === 401) {
      logoutBtn.click();
    }
    return;
  }
  const data = await res.json();
  renderInstances(data.items);
}

async function enterDashboard() {
  const meRes = await apiFetch("/auth/me");
  if (!meRes.ok) {
    clearTokens();
    return;
  }
  const me = await meRes.json();
  userEmailEl.textContent = `${me.email} (${me.role})`;
  userEmailEl.classList.remove("hidden");
  logoutBtn.classList.remove("hidden");
  authSection.classList.add("hidden");
  dashboardSection.classList.remove("hidden");
  await loadInstances();
}

if (getAccessToken()) {
  enterDashboard();
}
