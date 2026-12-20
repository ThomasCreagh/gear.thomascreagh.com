const API_BASE = "";

function getToken() {
  return localStorage.getItem("token");
}

function setToken(token) {
  localStorage.setItem("token", token);
}

function clearToken() {
  localStorage.removeItem("token");
}

async function apiFetch(path, options = {}) {
  const token = getToken();
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (options.body instanceof FormData) delete headers["Content-Type"];

  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch {
    throw new Error("Can't reach the server. Check your connection and try again.");
  }

  // A 401 from the login form means wrong details, not an expired session.
  if (res.status === 401 && path !== "/auth/login") {
    clearToken();
    window.location.href = "/index.html";
    // Never settle: the page is leaving, so nothing after this should run.
    return new Promise(() => {});
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(errorMessage(data, res.status));
  return data;
}

// Turn any error response into one readable sentence.
function errorMessage(data, status) {
  const detail = data.detail;
  // FastAPI validation errors are a list of {loc, msg}.
  if (Array.isArray(detail)) return detail.map(d => `${d.loc?.at(-1) ?? "input"}: ${d.msg}`).join("; ");
  if (typeof detail === "string") return detail;
  return status >= 500 ? "Something went wrong on our side. Please try again." : `Request failed (${status})`;
}

// Safety net: any error a page didn't catch is shown, never silently lost.
function showToast(message) {
  let toast = document.getElementById("toast");
  if (!toast) {
    toast = document.createElement("div");
    toast.id = "toast";
    toast.className = "toast";
    toast.setAttribute("role", "alert");
    document.body.appendChild(toast);
  }
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove("show"), 6000);
}
window.addEventListener("unhandledrejection", event => showToast(event.reason?.message || String(event.reason)));
window.addEventListener("error", event => showToast(event.message));

async function login(email, password) {
  const body = JSON.stringify({ email, password });
  const data = await apiFetch("/auth/login", {
    method: "POST",
    body,
  });
  setToken(data.access_token);
  return data;
}

async function getMe() {
  const me = await apiFetch("/auth/me");
  // Remembered so the nav can show the Admin link without waiting for this call.
  localStorage.setItem("isAdmin", String(Boolean(me.is_admin)));
  return me;
}

function logout() {
  clearToken();
  localStorage.removeItem("isAdmin");
  window.location.href = "/index.html";
}

function requireAuth() {
  if (!getToken()) window.location.href = "/index.html";
}

// Resolves to the admin user, or null after redirecting everyone else away.
async function requireAdmin() {
  if (!getToken()) {
    window.location.href = "/index.html";
    return null;
  }
  const me = await getMe();
  if (!me?.is_admin) {
    window.location.href = "/gear.html";
    return null;
  }
  return me;
}

// Escape text before putting it into innerHTML, so names, notes and other
// typed-in values show as text and can never run as HTML or script.
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[ch]);
}

// Loans are due at midnight at the start of the day after the last booked
// day, so show the last day the gear may be kept rather than that midnight.
// <img> showing the small preview the server makes for each upload. Photos
// uploaded before previews existed fall back to the full image. `name` is a
// server-generated filename, so it is safe to put in the markup.
function uploadImg(name, attrs = "") {
  const thumb = `/uploads/thumbs/${name.replace(/\.[^.]+$/, "")}.webp`;
  return `<img src="${thumb}" onerror="this.onerror=null; this.src='/uploads/${name}'" loading="lazy" decoding="async" ${attrs}>`;
}

// Server timestamps (created, returned, logged) are UTC but sent without a
// zone, which browsers would read as local time: an hour out in summer.
// Due and start dates are calendar dates, so they don't go through this.
function parseUtc(value) {
  return new Date(/Z|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`);
}

function formatDueDate(dueDate) {
  if (!dueDate) return "—";
  return new Date(new Date(dueDate).getTime() - 1).toLocaleDateString();
}

function showError(el, msg) {
  el.textContent = msg;
  el.style.display = "block";
}

// File pickers default to the gallery on some phones. Offer an explicit source
// choice before opening a photo input, while leaving desktop file pickers alone.
function choosePhotoSource(input) {
  if (input.dataset.photoSourceReady === "true") {
    delete input.dataset.photoSourceReady;
    return true;
  }

  let picker = document.getElementById("photo-source-picker");
  if (!picker) {
    picker = document.createElement("div");
    picker.id = "photo-source-picker";
    picker.setAttribute("role", "dialog");
    picker.setAttribute("aria-modal", "true");
    picker.setAttribute("aria-label", "Choose photo source");
    picker.style.cssText = "display:none;position:fixed;inset:0;z-index:1000;background:rgba(0,0,0,.5);align-items:center;justify-content:center;padding:1rem";
    picker.innerHTML = `
      <div style="width:min(360px,100%);background:#fff;border-radius:8px;padding:1.25rem;box-shadow:0 8px 24px rgba(0,0,0,.25)">
        <h2 style="margin:0 0 .5rem">Add a photo</h2>
        <p style="margin:0 0 1rem;color:#666">Where would you like to get it from?</p>
        <div style="display:flex;gap:.5rem;flex-wrap:wrap">
          <button type="button" class="btn btn-primary" onclick="openPhotoSource(true)">Take a picture</button>
          <button type="button" class="btn btn-secondary" onclick="openPhotoSource(false)">Choose from gallery</button>
          <button type="button" class="btn" onclick="closePhotoSource()">Cancel</button>
        </div>
      </div>`;
    document.body.appendChild(picker);
  }
  picker.photoInput = input;
  picker.style.display = "flex";
  return false;
}

function openPhotoSource(useCamera) {
  const picker = document.getElementById("photo-source-picker");
  const input = picker?.photoInput;
  closePhotoSource();
  if (!input) return;
  if (useCamera) input.setAttribute("capture", "environment");
  else input.removeAttribute("capture");
  input.dataset.photoSourceReady = "true";
  input.click();
}

function closePhotoSource() {
  const picker = document.getElementById("photo-source-picker");
  if (picker) {
    picker.style.display = "none";
    picker.photoInput = null;
  }
}
