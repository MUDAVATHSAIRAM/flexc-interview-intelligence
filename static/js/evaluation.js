/* Evaluation form helpers: unsaved-change warning, remarks hints, progress counter. */
(function () {
  "use strict";
  const form = document.getElementById("evaluationForm");
  if (!form) return;
  let dirty = false;
  form.addEventListener("input", function () { dirty = true; });
  form.addEventListener("change", function () { dirty = true; updateProgress(); });
  form.addEventListener("submit", function () { dirty = false; });
  window.addEventListener("beforeunload", function (e) { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

  const evidenceFor = (form.dataset.evidenceFor || "1,2,5").split(",");
  form.querySelectorAll(".competency-card").forEach(function (card) {
    const hint = card.querySelector("[data-evidence-hint]");
    card.querySelectorAll("input[type=radio]").forEach(function (r) {
      r.addEventListener("change", function () {
        if (hint) hint.classList.toggle("d-none", !evidenceFor.includes(r.value));
      });
      if (r.checked && hint) hint.classList.toggle("d-none", !evidenceFor.includes(r.value));
    });
  });

  function updateProgress() {
    const cards = form.querySelectorAll(".competency-card");
    let done = 0;
    cards.forEach(function (c) { if (c.querySelector("input[type=radio]:checked")) done++; });
    const out = document.getElementById("ratingProgress");
    if (out) out.textContent = done + " / " + cards.length + " competencies rated";
  }
  updateProgress();
})();
