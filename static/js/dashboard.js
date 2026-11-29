// Demo of async feature #1: check the current session via fetch() without reloading the page.
document.addEventListener("DOMContentLoaded", () => {
  const btn = document.getElementById("btn-check-session");
  if (!btn) return;
  btn.addEventListener("click", async () => {
    try {
      const me = await apiFetch("/api/me/");
      showToast(`Signed in as ${me.username} (${me.role})`, "success");
    } catch (err) {
      showToast(err.message, "danger");
    }
  });
});
