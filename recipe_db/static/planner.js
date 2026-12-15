// Small enhancements for the meal calendar and meal forms. Everything also works without JS.
(function () {
  "use strict";

  // Filter the recipe <select> as you type.
  function setupRecipeFilter(root) {
    var filter = root.querySelector("#recipe-filter");
    var select = root.querySelector("#meal-recipe");
    if (!filter || !select) return;
    filter.addEventListener("input", function () {
      var q = filter.value.trim().toLowerCase();
      var firstMatch = null;
      Array.prototype.forEach.call(select.options, function (opt) {
        if (!opt.value) return; // keep "No recipe"
        var match = !q || opt.text.toLowerCase().indexOf(q) !== -1;
        opt.hidden = !match;
        if (match && !firstMatch) firstMatch = opt;
      });
      if (q && firstMatch && (select.selectedIndex <= 0 || select.options[select.selectedIndex].hidden)) {
        firstMatch.selected = true;
      }
    });
    filter.addEventListener("keydown", function (e) {
      if (e.key === "Enter") e.preventDefault(); // don't submit while filtering
    });
  }

  // Only offer leftovers from meals on or before the chosen date.
  function setupLeftoverFilter(root) {
    var dateInput = root.querySelector("#meal-date");
    var select = root.querySelector("#meal-leftover");
    if (!dateInput || !select) return;
    function update() {
      var d = dateInput.value;
      Array.prototype.forEach.call(select.options, function (opt) {
        if (!opt.dataset.date) return;
        opt.hidden = !!d && opt.dataset.date > d;
        if (opt.hidden && opt.selected) select.value = "";
      });
    }
    dateInput.addEventListener("change", update);
    update();
    return update;
  }

  document.querySelectorAll("form").forEach(function (form) {
    setupRecipeFilter(form);
    setupLeftoverFilter(form);
  });

  // Calendar quick-add dialog.
  var dialog = document.getElementById("meal-dialog");
  if (!dialog || typeof dialog.showModal !== "function") return;
  var form = dialog.querySelector("form");
  var householdSize = form.querySelector("#meal-makes-for").value;

  function localToday() {
    var d = new Date();
    d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
    return d.toISOString().slice(0, 10);
  }

  function openDialog(opts) {
    form.reset();
    var filter = form.querySelector("#recipe-filter");
    filter.value = "";
    filter.dispatchEvent(new Event("input"));
    form.querySelector("#meal-date").value = opts.date || localToday();
    form.querySelector("#meal-type").value = opts.mealType || "dinner";
    form.querySelector("#meal-makes-for").value = opts.makesFor && opts.makesFor !== "0" ? opts.makesFor : householdSize;
    form.querySelector("#meal-recipe").value = opts.recipeId || "";
    form.querySelector("#meal-date").dispatchEvent(new Event("change"));
    dialog.showModal();
    (opts.recipeId ? form.querySelector("#meal-date") : filter).focus();
  }

  function openForSlot(slot) {
    openDialog({ date: slot.dataset.date, mealType: slot.dataset.mealType, makesFor: slot.dataset.missing });
  }

  document.querySelectorAll(".slot").forEach(function (slot) {
    slot.querySelector(".slot-add").addEventListener("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
      openForSlot(slot);
    });
    slot.addEventListener("click", function (e) {
      if (slot.classList.contains("empty") && !e.target.closest("a")) openForSlot(slot);
    });
  });

  document.querySelectorAll("[data-recipe-id]").forEach(function (link) {
    link.addEventListener("click", function (e) {
      e.preventDefault();
      openDialog({ recipeId: link.dataset.recipeId });
    });
  });

  dialog.querySelector("[data-close]").addEventListener("click", function () { dialog.close(); });
  dialog.addEventListener("click", function (e) {
    if (e.target === dialog) dialog.close(); // click on the backdrop
  });
})();
