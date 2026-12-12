/* FlexC – shared UI behaviour: sidebar, confirmations, loading state, password meter, tooltips. */
(function () {
  "use strict";
  const body = document.body;
  const KEY = "flexc.sidebar.collapsed";
  try {
    if (localStorage.getItem(KEY) === "1" && window.innerWidth >= 992) body.classList.add("sidebar-collapsed");
  } catch { /* Storage is optional. */ }

  document.querySelectorAll("[data-sidebar-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (window.innerWidth < 992) { body.classList.toggle("sidebar-open"); return; }
      body.classList.toggle("sidebar-collapsed");
      try { localStorage.setItem(KEY, body.classList.contains("sidebar-collapsed") ? "1" : "0"); }
      catch { /* Keep the sidebar usable when storage is blocked. */ }
      btn.setAttribute("aria-expanded", body.classList.contains("sidebar-collapsed") ? "false" : "true");
    });
  });
  const backdrop = document.querySelector(".sidebar-backdrop");
  if (backdrop) backdrop.addEventListener("click", function () { body.classList.remove("sidebar-open"); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") body.classList.remove("sidebar-open"); });

  // Confirmation dialog for any form/button with data-confirm.
  const modalEl = document.getElementById("confirmModal");
  let pendingForm = null;
  if (modalEl && window.bootstrap) {
    const modal = new bootstrap.Modal(modalEl);
    document.addEventListener("submit", function (e) {
      const form = e.target;
      const submitter = e.submitter;
      const message = (submitter && submitter.dataset.confirm) || form.dataset.confirm;
      if (!message || form.dataset.confirmed === "1") return;
      e.preventDefault();
      pendingForm = { form: form, submitter: submitter };
      modalEl.querySelector("[data-confirm-message]").textContent = message;
      modal.show();
    }, true);
    modalEl.querySelector("[data-confirm-ok]").addEventListener("click", function () {
      if (!pendingForm) return;
      pendingForm.form.dataset.confirmed = "1";
      if (pendingForm.submitter && pendingForm.submitter.name) {
        const h = document.createElement("input");
        h.type = "hidden"; h.name = pendingForm.submitter.name; h.value = pendingForm.submitter.value;
        pendingForm.form.appendChild(h);
      }
      modal.hide();
      pendingForm.form.submit();
    });
  }

  // Loading indicator + double-submit protection on forms.
  document.addEventListener("submit", function (e) {
    if (e.defaultPrevented) return;
    const form = e.target;
    if (form.dataset.noLoading !== undefined) return;
    if (form.dataset.submitting === "1") { e.preventDefault(); return; }
    form.dataset.submitting = "1";
    const isDownload = form.dataset.download !== undefined;
    if (!isDownload) body.classList.add("is-loading");
    setTimeout(function () { form.dataset.submitting = "0"; body.classList.remove("is-loading"); }, isDownload ? 1500 : 15000);
  });
  window.addEventListener("pageshow", function () { body.classList.remove("is-loading"); });

  // Password strength meter
  document.querySelectorAll("input[type=password][data-strength]").forEach(function (input) {
    const meter = document.createElement("div");
    meter.className = "password-meter"; meter.innerHTML = "<span></span>";
    input.insertAdjacentElement("afterend", meter);
    input.addEventListener("input", function () {
      const v = input.value; let s = 0;
      if (v.length >= 10) s++; if (/[A-Z]/.test(v) && /[a-z]/.test(v)) s++; if (/\d/.test(v)) s++; if (/[^A-Za-z0-9]/.test(v)) s++;
      const bar = meter.firstChild; bar.style.width = (s * 25) + "%";
      bar.style.background = ["#dc3545", "#dc3545", "#F7941D", "#0d6efd", "#198754"][s];
    });
  });

  // Auto-submit filters
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { el.form.submit(); });
  });

  if (window.bootstrap) {
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) { new bootstrap.Tooltip(el); });
  }
})();
