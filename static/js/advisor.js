// Advisor pages: dashboard (summary, risk chart, filterable trainee table) and review queues.
// All data comes from fetch() calls to /api/advisor/... - no page reloads.
(function () {
  const $ = (id) => document.getElementById(id);
  const RISK_BADGE = { ON_TRACK: "success", BEHIND: "warning", AT_RISK: "danger", COMPLETED: "primary", INACTIVE: "secondary" };
  const RISK_HEX = { ON_TRACK: "#198754", BEHIND: "#ffc107", AT_RISK: "#dc3545", COMPLETED: "#0d6efd", INACTIVE: "#6c757d" };
  const STATUS_BADGE = { SUBMITTED: "secondary", APPROVED: "success", REVISION: "warning" };

  const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

  // ---------------------------------------------------------------- dashboard
  let riskChart = null;

  async function loadSummary() {
    const s = await apiFetch("/api/advisor/summary/");
    $("stat-trainees").textContent = s.trainees;
    $("stat-logs").textContent = s.pending_logs;
    $("stat-reports").textContent = s.pending_reports;
    $("stat-risk").textContent = s.risk.AT_RISK;

    const keys = Object.keys(s.risk);
    if (riskChart) riskChart.destroy();
    riskChart = new Chart($("risk-chart"), {
      type: "doughnut",
      data: {
        labels: keys.map((k) => `${s.risk_labels[k]} (${s.risk[k]})`),
        datasets: [{ data: keys.map((k) => s.risk[k]), backgroundColor: keys.map((k) => RISK_HEX[k]) }],
      },
      options: { plugins: { legend: { position: "bottom" } } },
    });
  }

  function traineeRow(t) {
    const tr = el("tr");
    const nameCell = el("td");
    nameCell.append(el("div", "fw-semibold", t.name), el("div", "small text-muted", t.username));

    const bar = el("div", "progress-bar", `${t.progress_percent}%`);
    bar.style.width = `${t.progress_percent}%`;
    const prog = el("div", "progress");
    prog.style.minWidth = "120px";
    prog.setAttribute("role", "progressbar");
    prog.setAttribute("aria-valuenow", t.progress_percent);
    prog.setAttribute("aria-valuemin", "0");
    prog.setAttribute("aria-valuemax", "100");
    prog.append(bar);
    const progCell = el("td");
    progCell.append(prog);

    const riskCell = el("td");
    riskCell.append(el("span", `badge text-bg-${RISK_BADGE[t.risk] || "secondary"}`, t.risk_display));

    tr.append(
      nameCell,
      el("td", "", t.company),
      el("td", "", `${t.rendered_hours} / ${t.required_hours} h`),
      progCell,
      riskCell,
      el("td", "", `${t.pending_logs} logs · ${t.pending_reports} reports`),
    );
    return tr;
  }

  async function loadTrainees() {
    const params = new URLSearchParams({ risk: $("filter-risk").value, q: $("filter-q").value.trim() });
    const exportLink = $("export-link");
    if (exportLink) exportLink.href = `/advisor/export/hours.csv?${params}`;   // export matches the current filter
    const { trainees } = await apiFetch(`/api/advisor/trainees/?${params}`);
    const body = $("trainee-body");
    if (!trainees.length) {
      const tr = el("tr");
      const td = el("td", "text-center text-muted py-4", "No trainees match this filter.");
      td.colSpan = 6;
      tr.append(td);
      body.replaceChildren(tr);
    } else {
      body.replaceChildren(...trainees.map(traineeRow));
    }
  }

  async function initDashboard() {
    try {
      await Promise.all([loadSummary(), loadTrainees()]);
    } catch (err) {
      showToast(err.message, "danger");
    }
    const refresh = async () => { try { await loadTrainees(); } catch (err) { showToast(err.message, "danger"); } };
    $("filter-risk").addEventListener("change", refresh);
    $("filter-q").addEventListener("input", debounce(refresh));
  }

  // ---------------------------------------------------------------- reviews
  function reviewCard(kind, item) {
    const card = el("div", "card mb-3");
    const body = el("div", "card-body");
    const head = el("div", "d-flex justify-content-between align-items-start mb-2");
    const title = el("div");
    title.append(el("div", "fw-semibold", item.student), el("div", "small text-muted", item.company));
    const when = kind === "log" ? item.log_date : `Week of ${item.week_start}`;
    const right = el("div", "text-end");
    right.append(el("div", "small", when), el("span", `badge text-bg-${STATUS_BADGE[item.status] || "secondary"}`, item.status_display));
    head.append(title, right);
    body.append(head);

    if (kind === "log") {
      body.append(el("p", "mb-1", item.activities));
      if (item.learnings) body.append(el("p", "small text-muted mb-2", `Learnings: ${item.learnings}`));
    } else {
      const a = el("a", "btn btn-sm btn-outline-secondary mb-2", "Download PDF");
      a.href = `/advisor/reports/${Number(item.id)}/download/`;
      body.append(a);
    }

    if (item.status === "SUBMITTED") {
      const group = el("div", "mb-2");
      const ta = el("textarea", "form-control");
      ta.rows = 2;
      ta.maxLength = 1000;
      ta.placeholder = "Comment (required if requesting revision)";
      ta.setAttribute("aria-label", "Comment");
      const fb = el("div", "invalid-feedback");
      group.append(ta, fb);

      const approve = el("button", "btn btn-sm btn-success me-2", "Approve");
      const revise = el("button", "btn btn-sm btn-outline-warning", "Request revision");
      approve.type = revise.type = "button";
      const buttons = [approve, revise];
      approve.addEventListener("click", () => submitReview(kind, item.id, "APPROVED", ta, fb, buttons));
      revise.addEventListener("click", () => submitReview(kind, item.id, "REVISION", ta, fb, buttons));
      body.append(group, approve, revise);
    } else if (item.advisor_comment) {
      body.append(el("p", "small fst-italic mb-0", `Your comment: ${item.advisor_comment}`));
    }
    card.append(body);
    return card;
  }

  async function submitReview(kind, id, decision, textarea, feedback, buttons) {
    textarea.classList.remove("is-invalid");
    feedback.textContent = "";
    const comment = textarea.value.trim();
    if (decision === "REVISION" && !comment) {                      // layer 1: browser
      textarea.classList.add("is-invalid");
      feedback.textContent = "Add a comment explaining what to fix.";
      return;
    }
    buttons.forEach((b) => (b.disabled = true));
    try {
      await apiFetch(`/api/advisor/${kind}s/${Number(id)}/review/`, { method: "POST", body: { decision, comment } });
      showToast(decision === "APPROVED" ? "Approved." : "Sent back for revision.", "success");
      await loadQueues();
    } catch (err) {                                                  // layer 2: server
      buttons.forEach((b) => (b.disabled = false));
      if (err.errors && err.errors.comment) {
        textarea.classList.add("is-invalid");
        feedback.textContent = err.errors.comment.join(" ");
      }
      showToast(err.message, "danger");
    }
  }

  async function loadQueue(kind) {
    const status = $("review-status").value;
    const data = await apiFetch(`/api/advisor/${kind}s/?status=${encodeURIComponent(status)}`);
    const items = data[`${kind}s`];
    const holder = $(`review-${kind}s`);
    holder.replaceChildren(...(items.length ? items.map((i) => reviewCard(kind, i)) : [el("p", "text-muted", "Nothing to show here.")]));
    $(`count-${kind}s`).textContent = items.length;
  }

  async function loadQueues() {
    try { await Promise.all([loadQueue("log"), loadQueue("report")]); } catch (err) { showToast(err.message, "danger"); }
  }

  function initReviews() {
    loadQueues();
    $("review-status").addEventListener("change", loadQueues);
  }

  document.addEventListener("DOMContentLoaded", () => {
    if ($("trainee-body")) initDashboard();
    if ($("review-status")) initReviews();
  });
})();
