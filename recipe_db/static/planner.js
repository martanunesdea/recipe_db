// Small enhancements for the meal calendar and meal forms. Everything also works without JS:
// the server links a meal to a recipe whenever its title matches one.
(function () {
  "use strict";

  var MAX_RECIPES = 8;

  function norm(s) { return (s || "").trim().replace(/\s+/g, " ").toLowerCase(); }
  function isLeftovers(s) { return norm(s).indexOf("leftover") !== -1; }

  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // Bold the parts of `text` that match any query word.
  function highlight(text, words) {
    var html = escapeHtml(text);
    words.forEach(function (w) {
      if (!w) return;
      var re = new RegExp("(" + escapeHtml(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig");
      html = html.replace(re, "<mark>$1</mark>");
    });
    return html;
  }

  // ---------- title autocomplete ----------
  function setupTitle(form, data) {
    var input = form.querySelector("#meal-title");
    var list = form.querySelector("#meal-title-options");
    var hidden = form.querySelector("#meal-recipe-id");
    var status = form.querySelector("#meal-title-status");
    var leftoverField = form.querySelector("#leftover-field");
    var leftoverSelect = form.querySelector("#meal-leftover");
    if (!input || !list) return null;
    input.removeAttribute("list"); // our own list replaces the browser's datalist

    var items = [];
    var active = -1;

    function exactRecipe(title) {
      var t = norm(title);
      if (!t) return null;
      var preferred = hidden.value;
      var matches = data.recipes.filter(function (r) { return norm(r.title) === t; });
      return matches.filter(function (r) { return String(r.id) === preferred; })[0] || matches[0] || null;
    }

    function updateState() {
      var recipe = exactRecipe(input.value);
      hidden.value = recipe ? recipe.id : "";
      status.classList.toggle("linked", !!recipe);
      if (recipe) {
        status.textContent = "✓ From your recipes";
      } else if (input.value.trim() && !data.quick.some(function (t) { return norm(t) === norm(input.value); })) {
        status.textContent = "Not a saved recipe: it'll go on the calendar as “" + input.value.trim() + "”.";
      } else {
        status.textContent = "";
      }
      if (leftoverField) {
        var show = isLeftovers(input.value) || (leftoverSelect && leftoverSelect.value);
        leftoverField.hidden = !show;
      }
    }

    function close() {
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      active = -1;
    }

    function setActive(i) {
      var options = list.querySelectorAll("[role=option]");
      if (!options.length) return;
      active = (i + options.length) % options.length;
      options.forEach(function (o, n) { o.setAttribute("aria-selected", n === active ? "true" : "false"); });
      input.setAttribute("aria-activedescendant", options[active].id);
      options[active].scrollIntoView({ block: "nearest" });
    }

    function choose(item) {
      input.value = item.title;
      if (item.id) hidden.value = item.id;
      close();
      updateState();
      if (isLeftovers(item.title) && leftoverSelect) leftoverSelect.focus();
    }

    function render() {
      var q = norm(input.value);
      var words = q.split(" ").filter(Boolean);
      var recipes = data.recipes.filter(function (r) {
        var t = norm(r.title);
        return words.every(function (w) { return t.indexOf(w) !== -1; });
      });
      // Titles that start with what you typed come first.
      recipes.sort(function (a, b) {
        var pa = norm(a.title).indexOf(q) === 0 ? 0 : 1, pb = norm(b.title).indexOf(q) === 0 ? 0 : 1;
        return pa - pb || a.title.localeCompare(b.title);
      });
      recipes = recipes.slice(0, MAX_RECIPES);
      var quick = data.quick.filter(function (t) {
        return !q || norm(t).indexOf(q) !== -1;
      });

      items = [];
      var html = "";
      if (recipes.length) {
        html += '<li class="group" role="presentation">Your recipes</li>';
        recipes.forEach(function (r) {
          items.push({ id: r.id, title: r.title });
          html += '<li role="option" id="meal-opt-' + (items.length - 1) + '" data-i="' + (items.length - 1) + '">' +
            "<span>" + highlight(r.title, words) + "</span><span class=\"kind\">recipe</span></li>";
        });
      }
      if (quick.length) {
        html += '<li class="group" role="presentation">Quick options</li>';
        quick.forEach(function (t) {
          items.push({ id: null, title: t });
          html += '<li role="option" id="meal-opt-' + (items.length - 1) + '" data-i="' + (items.length - 1) + '">' +
            "<span>" + highlight(t, words) + "</span></li>";
        });
      }
      var typed = input.value.trim();
      if (typed && !exactRecipe(typed) && !quick.some(function (t) { return norm(t) === q; })) {
        items.push({ id: null, title: typed });
        html += '<li role="option" id="meal-opt-' + (items.length - 1) + '" data-i="' + (items.length - 1) + '">' +
          "<span>Use “" + escapeHtml(typed) + "”</span><span class=\"kind\">no recipe</span></li>";
      }

      list.innerHTML = html;
      active = -1;
      if (items.length) {
        list.hidden = false;
        input.setAttribute("aria-expanded", "true");
      } else {
        close();
      }
    }

    input.addEventListener("input", function () { render(); updateState(); });
    input.addEventListener("focus", render);
    input.addEventListener("blur", function () { setTimeout(close, 150); });
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { e.preventDefault(); if (list.hidden) render(); setActive(active + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); setActive(active - 1); }
      else if (e.key === "Enter" && !list.hidden && active >= 0) { e.preventDefault(); choose(items[active]); }
      else if (e.key === "Escape" && !list.hidden) { e.preventDefault(); e.stopPropagation(); close(); }
    });
    // mousedown (not click) so it fires before the input loses focus.
    list.addEventListener("mousedown", function (e) {
      var li = e.target.closest("[role=option]");
      if (!li) return;
      e.preventDefault();
      choose(items[Number(li.dataset.i)]);
    });
    if (leftoverSelect) leftoverSelect.addEventListener("change", updateState);

    updateState();
    return { refresh: updateState, close: close };
  }

  // Only offer leftovers from meals before the chosen date and meal (lunch comes before dinner).
  // Options are rebuilt rather than hidden: Safari ignores hidden <option>s.
  function setupLeftoverFilter(form) {
    var dateInput = form.querySelector("#meal-date");
    var typeInput = form.querySelector("#meal-type");
    var select = form.querySelector("#meal-leftover");
    if (!dateInput || !select) return null;
    var all = Array.prototype.slice.call(select.options).filter(function (o) { return o.dataset.date; });
    function slot(d, t) { return d + (t === "dinner" ? "~2" : "~1"); }
    function update() {
      var current = select.value;
      var target = dateInput.value ? slot(dateInput.value, typeInput ? typeInput.value : "dinner") : null;
      all.forEach(function (o) { if (o.parentNode) select.removeChild(o); });
      all.forEach(function (o) {
        if (!target || slot(o.dataset.date, o.dataset.mealType) < target) select.appendChild(o);
      });
      select.value = all.some(function (o) { return o.parentNode && o.value === current; }) ? current : "";
      select.disabled = select.options.length <= 1;
      select.options[0].text = select.disabled ? "— No earlier meals with spare portions —" : "— Not specified —";
    }
    dateInput.addEventListener("change", update);
    if (typeInput) typeInput.addEventListener("change", update);
    update();
    return update;
  }

  var dataEl = document.getElementById("meal-autocomplete-data");
  var data = dataEl ? JSON.parse(dataEl.textContent) : { recipes: [], quick: [] };
  var titleControls = null;
  document.querySelectorAll("form").forEach(function (form) {
    if (!form.querySelector("#meal-title")) return;
    titleControls = setupTitle(form, data);
    setupLeftoverFilter(form);
  });

  // ---------- calendar quick-add dialog ----------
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
    form.querySelector("#meal-title").value = opts.title || "";
    form.querySelector("#meal-recipe-id").value = opts.recipeId || "";
    form.querySelector("#meal-date").value = opts.date || localToday();
    form.querySelector("#meal-type").value = opts.mealType || "dinner";
    form.querySelector("#meal-makes-for").value = opts.makesFor && opts.makesFor !== "0" ? opts.makesFor : householdSize;
    form.querySelector("#meal-date").dispatchEvent(new Event("change"));
    if (titleControls) titleControls.refresh();
    dialog.showModal();
    if (opts.title) {
      form.querySelector("#meal-date").focus();
    } else {
      form.querySelector("#meal-title").focus();
    }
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
      openDialog({ recipeId: link.dataset.recipeId, title: link.dataset.recipeTitle });
    });
  });

  dialog.querySelector("[data-close]").addEventListener("click", function () { dialog.close(); });
  dialog.addEventListener("click", function (e) {
    if (e.target === dialog) dialog.close(); // click on the backdrop
  });
})();
