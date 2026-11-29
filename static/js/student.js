// Student pages: dashboard (clock, progress, chart, revision notice), daily logs, weekly reports.
// Every server interaction uses fetch() via apiFetch() - no page reloads.
(function () {
  const $ = (id) => document.getElementById(id);
  const STATUS_COLOR = { SUBMITTED: "secondary", APPROVED: "success", REVISION: "warning" };
  const todayISO = () => new Date().toLocaleDateString("sv-SE");   // YYYY-MM-DD in local time

  // ---------------------------------------------------------------- dashboard
  let timer = null;
  let chart = null;

  const pad = (n) => String(n).padStart(2, "0");
  function fmtDuration(ms) {
    const s = Math.max(0, Math.floor(ms / 1000));
    return `${pad(Math.floor(s / 3600))}:${pad(Math.floor((s % 3600) / 60))}:${pad(s % 60)}`;
  }

  function renderSummary(s) {
    $("hours-text").textContent = `${s.rendered_hours} of ${s.required_hours} hours`;
    const bar = $("progress-bar");
    bar.style.width = `${s.progress_percent}%`;
    bar.textContent = `${s.progress_percent}%`;
    bar.setAttribute("aria-valuenow", s.progress_percent);

    const notice = $("revision-alert");
    if (notice) {
      const { logs, reports } = s.revisions;
      notice.classList.toggle("d-none", logs + reports === 0);
      $("revision-text").textContent = `Your advisor sent back ${logs} log(s) and ${reports} report(s) for revision.`;
    }

    const btn = $("btn-clock");
    const status = $("clock-status");
    const elapsed = $("clock-elapsed");
    clearInterval(timer);
    if (s.open_entry) {
      btn.textContent = "Clock out";
      btn.className = "btn btn-danger";
      status.textContent = "You are clocked in.";
      const start = new Date(s.open_entry.clock_in).getTime();
      const tick = () => (elapsed.textContent = fmtDuration(Date.now() - start));
      tick();
      timer = setInterval(tick, 1000);
    } else {
      btn.textContent = "Clock in";
      btn.className = "btn btn-ojt";
      status.textContent = "You are not clocked in.";
      elapsed.textContent = "";
    }
  }

  async function loadChart() {
    const d = await apiFetch("/api/student/hours-by-day/");
    if (chart) chart.destroy();
    chart = new Chart($("hours-chart"), {
      type: "bar",
      data: { labels: d.labels, datasets: [{ label: "Hours", data: d.hours, backgroundColor: "#1f4e79" }] },
      options: {
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, title: { display: true, text: "Hours" } } },
      },
    });
  }

  async function initDashboard() {
    const btn = $("btn-clock");
    try {
      renderSummary(await apiFetch("/api/student/summary/"));
      await loadChart();
    } catch (err) {
      showToast(err.message, "warning");
      btn.disabled = true;
      return;
    }
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const res = await apiFetch("/api/student/clock/", { method: "POST" });
        renderSummary(res);
        showToast(res.action === "clocked_in" ? "Clocked in. Have a productive day!" : "Clocked out. Session saved.", "success");
        if (res.action === "clocked_out") await loadChart();
      } catch (err) {
        showToast(err.message, "danger");
      } finally {
        btn.disabled = false;
      }
    });
  }

  // ---------------------------------------------------------------- daily logs
  function textareaGroup(name, label, value, required) {
    const g = el("div", "mb-2");
    const ta = el("textarea", "form-control");
    ta.name = name;
    ta.rows = name === "activities" ? 3 : 2;
    ta.maxLength = 2000;
    ta.required = required;
    ta.value = value;
    ta.setAttribute("aria-label", label);
    g.append(ta, el("div", "invalid-feedback", required ? "This field is required." : ""));
    return g;
  }

  function logEditForm(log) {
    const form = el("form", "mt-2");
    form.noValidate = true;
    const save = el("button", "btn btn-sm btn-ojt me-2", "Resubmit");
    save.type = "submit";
    const cancel = el("button", "btn btn-sm btn-outline-secondary", "Cancel");
    cancel.type = "button";
    cancel.addEventListener("click", () => loadLogs().catch((e) => showToast(e.message, "danger")));
    form.append(textareaGroup("activities", "Activities", log.activities, true),
                textareaGroup("learnings", "Learnings", log.learnings, false), save, cancel);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearFieldErrors(form);
      if (!form.checkValidity()) { form.classList.add("was-validated"); return; }   // layer 1: browser
      save.disabled = true;
      try {
        await apiFetch(`/api/student/logs/${Number(log.id)}/`, {
          method: "PUT",
          body: { activities: form.activities.value, learnings: form.learnings.value },
        });
        showToast("Resubmitted for review.", "success");
        await loadLogs();
      } catch (err) {                                                                  // layer 2: server
        if (err.errors) showFieldErrors(form, err.errors);
        showToast(err.message, "danger");
        save.disabled = false;
      }
    });
    return form;
  }

  function logCard(log) {
    const card = el("div", "card mb-3");
    const body = el("div", "card-body");
    const head = el("div", "d-flex justify-content-between align-items-start mb-2");
    head.append(el("h3", "h6 mb-0", log.log_date), el("span", `badge text-bg-${STATUS_COLOR[log.status] || "secondary"}`, log.status_display));
    body.append(head, el("p", "mb-1", log.activities));
    if (log.learnings) body.append(el("p", "small text-muted mb-1", `Learnings: ${log.learnings}`));
    if (log.advisor_comment) body.append(el("p", "small fst-italic mb-1", `Advisor: ${log.advisor_comment}`));
    if (log.status === "REVISION") {
      const btn = el("button", "btn btn-sm btn-warning mt-1", "Edit & resubmit");
      btn.type = "button";
      btn.addEventListener("click", () => btn.replaceWith(logEditForm(log)));
      body.append(btn);
    }
    card.append(body);
    return card;
  }

  async function loadLogs() {
    const list = $("log-list");
    const { logs } = await apiFetch("/api/student/logs/");
    list.replaceChildren(...(logs.length ? logs.map(logCard) : [el("p", "text-muted", "No logs yet. Submit your first one!")]));
  }

  async function initLogs() {
    const form = $("log-form");
    form.log_date.max = todayISO();
    form.log_date.value = todayISO();
    try { await loadLogs(); } catch (err) { showToast(err.message, "warning"); }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearFieldErrors(form);
      if (!form.checkValidity()) { form.classList.add("was-validated"); return; }
      const btn = form.querySelector("button[type=submit]");
      btn.disabled = true;
      try {
        await apiFetch("/api/student/logs/", {
          method: "POST",
          body: { log_date: form.log_date.value, activities: form.activities.value, learnings: form.learnings.value },
        });
        showToast("Daily log saved.", "success");
        form.reset();
        form.log_date.value = todayISO();
        form.classList.remove("was-validated");
        await loadLogs();
      } catch (err) {
        if (err.errors) showFieldErrors(form, err.errors);
        showToast(err.message, "danger");
      } finally {
        btn.disabled = false;
      }
    });
  }

  // ---------------------------------------------------------------- weekly reports
  function pdfProblem(file) {
    if (!file) return "Choose a PDF file.";
    if (!file.name.toLowerCase().endsWith(".pdf")) return "Only .pdf files are allowed.";
    if (file.size > 5 * 1024 * 1024) return "File is too large (maximum 5 MB).";
    return null;
  }

  function reportResubmitForm(r) {
    const form = el("form", "mt-2");
    form.noValidate = true;
    const g = el("div", "mb-2");
    const input = el("input", "form-control form-control-sm");
    input.type = "file";
    input.name = "pdf_file";
    input.accept = "application/pdf,.pdf";
    input.setAttribute("aria-label", "Corrected PDF");
    g.append(input, el("div", "invalid-feedback"));
    const btn = el("button", "btn btn-sm btn-ojt", "Upload corrected PDF");
    btn.type = "submit";
    form.append(g, btn);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearFieldErrors(form);
      const problem = pdfProblem(input.files[0]);                                      // layer 1: browser
      if (problem) { showFieldErrors(form, { pdf_file: [problem] }); return; }
      btn.disabled = true;
      try {
        await apiFetch(`/api/student/reports/${Number(r.id)}/resubmit/`, { method: "POST", body: new FormData(form) });
        showToast("Corrected report resubmitted.", "success");
        await loadReports();
      } catch (err) {                                                                  // layer 2: server
        if (err.errors) showFieldErrors(form, err.errors);
        showToast(err.message, "danger");
        btn.disabled = false;
      }
    });
    return form;
  }

  function reportRow(r) {
    const row = el("li", "list-group-item");
    const top = el("div", "d-flex justify-content-between align-items-center");
    const left = el("div");
    left.append(el("div", "fw-semibold", `Week of ${r.week_start}`));
    if (r.advisor_comment) left.append(el("div", "small fst-italic", `Advisor: ${r.advisor_comment}`));
    top.append(left, el("span", `badge text-bg-${STATUS_COLOR[r.status] || "secondary"}`, r.status_display));
    row.append(top);
    if (r.status === "REVISION") row.append(reportResubmitForm(r));
    return row;
  }

  async function loadReports() {
    const list = $("report-list");
    const { reports } = await apiFetch("/api/student/reports/");
    list.replaceChildren(...(reports.length ? reports.map(reportRow) : [el("li", "list-group-item text-muted", "No reports uploaded yet.")]));
  }

  async function initReports() {
    const form = $("report-form");
    form.week_start.max = todayISO();
    try { await loadReports(); } catch (err) { showToast(err.message, "warning"); }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearFieldErrors(form);
      const errors = {};
      const wk = form.week_start.value;
      if (!wk) errors.week_start = ["Choose the Monday of the week."];
      else if (new Date(`${wk}T00:00:00`).getDay() !== 1) errors.week_start = ["Week start must be a Monday."];
      const problem = pdfProblem(form.pdf_file.files[0]);
      if (problem) errors.pdf_file = [problem];
      if (Object.keys(errors).length) { showFieldErrors(form, errors); return; }

      const btn = form.querySelector("button[type=submit]");
      btn.disabled = true;
      try {
        await apiFetch("/api/student/reports/", { method: "POST", body: new FormData(form) });
        showToast("Weekly report uploaded.", "success");
        form.reset();
        await loadReports();
      } catch (err) {
        if (err.errors) showFieldErrors(form, err.errors);
        showToast(err.message, "danger");
      } finally {
        btn.disabled = false;
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    if ($("btn-clock")) initDashboard();
    if ($("log-form")) initLogs();
    if ($("report-form")) initReports();
  });
})();
