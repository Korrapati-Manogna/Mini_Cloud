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
const instanceQuotaBadge = document.getElementById("instance-quota-badge");
const storageQuotaBadge = document.getElementById("storage-quota-badge");
const storageRefreshBtn = document.getElementById("storage-refresh-btn");
const uploadForm = document.getElementById("upload-form");
const objectsBody = document.getElementById("objects-body");
const billingSummaryBadge = document.getElementById("billing-summary-badge");
const billingRefreshBtn = document.getElementById("billing-refresh-btn");
const billingCsvBtn = document.getElementById("billing-csv-btn");
const billingBody = document.getElementById("billing-body");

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
  const isFormData = options.body instanceof FormData;
  const baseHeaders = isFormData ? {} : { "Content-Type": "application/json" };
  const headers = { ...baseHeaders, ...(options.headers || {}) };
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

async function pollJobUntilDone(jobId, actionLabel) {
  for (let i = 0; i < 45; i++) {
    const res = await apiFetch(`/jobs/${jobId}`);
    if (!res.ok) break;
    const job = await res.json();
    if (job.status === "succeeded") {
      showAlert(`${actionLabel} completed.`);
      await loadInstances();
      return;
    }
    if (job.status === "failed") {
      showAlert(`${actionLabel} failed: ${job.error_message || "unknown error"}`, "error");
      await loadInstances();
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 750));
  }
  await loadInstances();
}

launchForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const name = document.getElementById("instance-name").value.trim();
  const instance_type = document.getElementById("instance-type").value;
  const image = document.getElementById("instance-image").value;

  const btn = document.getElementById("launch-btn");
  btn.disabled = true;
  btn.textContent = "Queuing...";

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
    showAlert(`Launch job ${data.id.slice(0, 8)} queued (${data.status}). Provisioning...`);
    launchForm.reset();
    await loadInstances();
    pollJobUntilDone(data.id, `Launch "${name}"`);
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
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    showAlert(data.detail || `Failed to ${action} instance`, "error");
    return;
  }
  showAlert(`Job ${data.id.slice(0, 8)} queued (${action})...`);
  await loadInstances();
  pollJobUntilDone(data.id, `Instance ${action}`);
}

function renderInstances(items) {
  instancesBody.innerHTML = "";
  if (!items.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 8;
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

    const urlTd = document.createElement("td");
    if (inst.url && inst.status === "running") {
      const link = document.createElement("a");
      link.href = inst.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.className = "instance-link";
      link.textContent = inst.url.replace(/^https?:\/\//, "");
      urlTd.appendChild(link);
    } else {
      urlTd.textContent = "-";
    }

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

    tr.append(nameTd, typeTd, limitsTd, imageTd, statusTd, urlTd, cidTd, actionsTd);
    instancesBody.appendChild(tr);
  }
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function renderObjects(data) {
  storageQuotaBadge.textContent = `Bucket: ${data.bucket_name} | ${formatBytes(data.used_bytes)} / ${data.max_storage_mb} MB`;
  objectsBody.innerHTML = "";
  if (!data.items.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 4;
    td.className = "empty";
    td.textContent = "No objects in your bucket yet.";
    tr.appendChild(td);
    objectsBody.appendChild(tr);
    return;
  }

  for (const obj of data.items) {
    const tr = document.createElement("tr");
    const keyTd = document.createElement("td");
    keyTd.textContent = obj.key;

    const sizeTd = document.createElement("td");
    sizeTd.textContent = formatBytes(obj.size_bytes);

    const modTd = document.createElement("td");
    modTd.textContent = obj.last_modified ? new Date(obj.last_modified).toLocaleString() : "-";

    const actionsTd = document.createElement("td");
    const dlBtn = document.createElement("button");
    dlBtn.className = "btn btn-secondary btn-sm";
    dlBtn.textContent = "Download";
    dlBtn.addEventListener("click", () => downloadObject(obj.key));

    const delBtn = document.createElement("button");
    delBtn.className = "btn btn-danger btn-sm";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", () => deleteObject(obj.key));

    actionsTd.append(dlBtn, delBtn);
    tr.append(keyTd, sizeTd, modTd, actionsTd);
    objectsBody.appendChild(tr);
  }
}

async function loadQuota() {
  const res = await apiFetch("/auth/quota");
  if (!res.ok) return;
  const quota = await res.json();
  instanceQuotaBadge.textContent = `${quota.active_instances} / ${quota.max_instances} active instances`;
}

async function loadObjects() {
  const res = await apiFetch("/storage/objects");
  if (!res.ok) return;
  const data = await res.json();
  renderObjects(data);
}

async function downloadObject(key) {
  const encoded = key.split("/").map(encodeURIComponent).join("/");
  const res = await apiFetch(`/storage/objects/${encoded}`);
  if (!res.ok) {
    showAlert("Failed to download object", "error");
    return;
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = key.split("/").pop() || "download";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function deleteObject(key) {
  clearAlert();
  const encoded = key.split("/").map(encodeURIComponent).join("/");
  const res = await apiFetch(`/storage/objects/${encoded}`, { method: "DELETE" });
  if (!res.ok) {
    showAlert("Failed to delete object", "error");
    return;
  }
  showAlert(`Deleted "${key}".`);
  await loadObjects();
}

storageRefreshBtn.addEventListener("click", loadObjects);

uploadForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const fileInput = document.getElementById("file-input");
  const keyInput = document.getElementById("object-key-input");
  if (!fileInput.files.length) return;

  const formData = new FormData();
  formData.append("file", fileInput.files[0]);
  if (keyInput.value.trim()) {
    formData.append("key", keyInput.value.trim());
  }

  const btn = document.getElementById("upload-btn");
  btn.disabled = true;
  btn.textContent = "Uploading...";
  try {
    const res = await apiFetch("/storage/objects", { method: "POST", body: formData });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      showAlert(data.detail || "Upload failed", "error");
      return;
    }
    showAlert(`Uploaded "${data.key}" (${formatBytes(data.size_bytes)})`);
    uploadForm.reset();
    await loadObjects();
  } finally {
    btn.disabled = false;
    btn.textContent = "Upload Object";
  }
});

async function loadBilling() {
  const res = await apiFetch("/billing/usage");
  if (!res.ok) return;
  const data = await res.json();
  billingSummaryBadge.textContent = `Month: ${data.month} | Total Runtime: ${data.total_seconds.toFixed(1)}s | Estimated Cost: $${data.total_cost_usd.toFixed(6)}`;
  billingBody.innerHTML = "";
  if (!data.by_instance.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 6;
    td.className = "empty";
    td.textContent = "No usage recorded this month yet.";
    tr.appendChild(td);
    billingBody.appendChild(tr);
    return;
  }

  for (const item of data.by_instance) {
    const tr = document.createElement("tr");
    const nameTd = document.createElement("td");
    nameTd.textContent = item.instance_name;
    const typeTd = document.createElement("td");
    typeTd.textContent = item.instance_type;
    const rateTd = document.createElement("td");
    rateTd.textContent = `$${item.hourly_rate_usd.toFixed(2)}`;
    const durTd = document.createElement("td");
    durTd.textContent = item.duration_seconds.toFixed(1);
    const costTd = document.createElement("td");
    costTd.textContent = `$${item.cost_usd.toFixed(6)}`;
    const stateTd = document.createElement("td");
    stateTd.textContent = item.still_running ? "running" : "stopped/terminated";
    tr.append(nameTd, typeTd, rateTd, durTd, costTd, stateTd);
    billingBody.appendChild(tr);
  }
}

billingRefreshBtn.addEventListener("click", loadBilling);

billingCsvBtn.addEventListener("click", async () => {
  const res = await apiFetch("/billing/report?export=csv");
  if (!res.ok) {
    showAlert("Failed to export billing CSV", "error");
    return;
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "minicloud-billing-report.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
});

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
  await Promise.all([loadQuota(), loadBilling()]);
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
  await Promise.all([loadInstances(), loadObjects(), loadBilling()]);
}

if (getAccessToken()) {
  enterDashboard();
}
