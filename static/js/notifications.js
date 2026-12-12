/* Notification dropdown: mark an item read when clicked (falls back to plain links without JS). */
(function () {
  "use strict";
  document.querySelectorAll("[data-notification-link]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      const form = document.getElementById("notif-read-" + a.dataset.notificationLink);
      if (form) { e.preventDefault(); form.submit(); }
    });
  });
})();
