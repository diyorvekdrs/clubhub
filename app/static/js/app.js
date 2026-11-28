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
document.querySelectorAll("form.needs-validation").forEach((form) => {
  form.addEventListener("submit", (event) => {
    form.querySelectorAll("[data-match]").forEach((input) => {
      const other = form.querySelector(`[name="${input.dataset.match}"]`);
      input.setCustomValidity(other && input.value !== other.value ? "Passwords must match." : "");
    });
    if (!form.checkValidity()) {
      event.preventDefault();
      event.stopPropagation();
    }
    form.classList.add("was-validated");
  });
});
