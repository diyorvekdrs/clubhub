// Shared client-side code. Kept in a file (not inline) so the Content
// Security Policy can block inline scripts.

// fetch() wrapper: sends the CSRF token and JSON, and turns API errors into
// exceptions with the server's message.
window.api = async function (url, { method = "GET", body } = {}) {
  const token = document.querySelector('meta[name="csrf-token"]').content;
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json", "X-CSRFToken": token },
    body: body ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error?.message || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
};

// Client-side validation: quick feedback before the form is sent.
// The server validates again; this is only for usability.
function checkCustomRules(form) {
  form.querySelectorAll("[data-after]").forEach((input) => {
    const start = form.querySelector(`[name="${input.dataset.after}"]`);
    input.setCustomValidity(start && input.value && input.value <= start.value ? "Must be after the start time." : "");
  });
  form.querySelectorAll("[data-match]").forEach((input) => {
    const other = form.querySelector(`[name="${input.dataset.match}"]`);
    input.setCustomValidity(other && input.value !== other.value ? "Passwords must match." : "");
  });
}

document.querySelectorAll("form.needs-validation").forEach((form) => {
  // After the first try, re-check while the user types so the red/green state updates straight away
  form.addEventListener("input", () => {
    if (form.classList.contains("was-validated")) checkCustomRules(form);
  });
  form.addEventListener("submit", (event) => {
    checkCustomRules(form);
    if (!form.checkValidity()) {
      event.preventDefault();
      event.stopPropagation();
    }
    form.classList.add("was-validated");
  });
});

// Ask before destructive form submits (e.g. deleting an event)
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});
