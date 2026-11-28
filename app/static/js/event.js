// Register / cancel without reloading the page, and update the seat counter
// from the server's answer (the server, not the browser, decides if there is a seat).
const box = document.getElementById("reg-box");
if (box) {
  const msg = document.getElementById("reg-msg");
  const seats = document.getElementById("seats-left");
  const url = `/api/events/${box.dataset.eventId}/registration`;

  box.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const registering = button.dataset.action === "register";
    button.disabled = true;
    msg.className = "small mt-2 text-body-secondary";
    msg.textContent = registering ? "Booking your place…" : "Cancelling…";
    try {
      const data = await api(url, { method: registering ? "POST" : "DELETE" });
      seats.textContent = Math.max(data.seats_left, 0);
      button.dataset.action = registering ? "cancel" : "register";
      button.className = registering ? "btn btn-outline-danger w-100" : "btn btn-primary w-100";
      button.textContent = registering ? "Cancel my place" : "Register";
      msg.className = "small mt-2 text-success";
      msg.textContent = registering ? "You're registered." : "Your place was cancelled.";
    } catch (err) {
      msg.className = "small mt-2 text-danger";
      msg.textContent = err.message;
    } finally {
      button.disabled = false;
    }
  });
}
