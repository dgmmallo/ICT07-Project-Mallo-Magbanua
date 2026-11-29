// Shared helpers: fetch() wrapper (CSRF + JSON + FormData), toasts, and form-error display.
const csrfToken = () => document.querySelector('meta[name="csrf-token"]').content;

async function apiFetch(url, { method = "GET", body = null } = {}) {
  const opts = {
    method,
    credentials: "same-origin",
    headers: { "X-CSRFToken": csrfToken(), "X-Requested-With": "XMLHttpRequest" },
  };
  if (body instanceof FormData) {
    opts.body = body;                                   // browser sets the multipart boundary
  } else if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || `Request failed (${res.status})`);
    err.errors = data.errors || null;                   // {field: [messages]}
    throw err;
  }
  return data;
}

function showToast(message, variant = "primary") {
  const holder = document.getElementById("toast-holder");
  const el = document.createElement("div");
  el.className = `toast align-items-center text-bg-${variant} border-0`;
  el.setAttribute("role", "alert");
  el.innerHTML = '<div class="d-flex"><div class="toast-body"></div>' +
    '<button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button></div>';
  el.querySelector(".toast-body").textContent = message;   // textContent => XSS-safe
  holder.appendChild(el);
  const toast = new bootstrap.Toast(el, { delay: 4000 });
  el.addEventListener("hidden.bs.toast", () => el.remove());
  toast.show();
}

function clearFieldErrors(form) {
  form.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
  form.querySelectorAll(".invalid-feedback").forEach((el) => (el.textContent = ""));
}

function showFieldErrors(form, errors) {
  for (const [name, msgs] of Object.entries(errors)) {
    const input = form.querySelector(`[name="${name}"]`);
    if (!input) continue;
    input.classList.add("is-invalid");
    const fb = input.parentElement.querySelector(".invalid-feedback");
    if (fb) fb.textContent = msgs.join(" ");
  }
}

// Tiny safe DOM builder: el("div", "card", "text") - text is always set via textContent.
function el(tag, className = "", text = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}
