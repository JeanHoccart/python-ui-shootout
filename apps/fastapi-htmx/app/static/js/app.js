// Helpdesk: the small amount of behaviour htmx and Bootstrap do not cover.
// Everything else (fetching, swapping, history, live updates) is declared in the templates.
"use strict";

const Helpdesk = (() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const on = (type, sel, fn) => document.addEventListener(type, (e) => {
    const el = e.target.closest?.(sel);
    if (el) fn(e, el);
  });

  // Keep the value of the field being edited when a live refresh morphs the panel.
  if (window.Idiomorph) Idiomorph.defaults.ignoreActiveValue = true;

  // ── theme: light / dark / system, remembered in this browser ──────────
  const media = matchMedia("(prefers-color-scheme: dark)");
  const storedTheme = () => { try { return localStorage.getItem("theme") || "auto"; } catch { return "auto"; } };
  function applyTheme(choice = storedTheme()) {
    const dark = choice === "dark" || (choice === "auto" && media.matches);
    document.documentElement.dataset.bsTheme = dark ? "dark" : "light";
    $$("[data-theme-value]").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.themeValue === choice)));
  }
  on("click", "[data-theme-value]", (_, el) => {
    try {
      if (el.dataset.themeValue === "auto") localStorage.removeItem("theme");
      else localStorage.setItem("theme", el.dataset.themeValue);
    } catch { /* storage unavailable: still switch for this page */ }
    applyTheme(el.dataset.themeValue);
  });
  media.addEventListener("change", () => applyTheme());
  applyTheme();

  // ── keyboard: Ctrl/⌘+K focuses search, Escape closes the panel ────────
  if (/Mac|iPhone|iPad/.test(navigator.platform)) $$(".search-kbd").forEach((k) => { k.textContent = "⌘K"; });
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      const search = $("#search");
      search.focus();
      search.select();
    } else if (e.key === "Escape" && !e.defaultPrevented &&
               !e.target.closest(".modal, .dropdown, .offcanvas, [data-combobox]")) {
      $("[data-close-panel]")?.click();
    }
  });

  // ── list: status toggle buttons drive hidden checkboxes of the filter form ──
  on("click", "[data-toggle-input]", (_, button) => {
    const input = document.getElementById(button.dataset.toggleInput);
    input.checked = !input.checked;
    button.setAttribute("aria-pressed", String(input.checked));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  });

  // ── list: selection and the bulk bar ─────────────────────────────────
  const rowBoxes = () => $$('#rows input[name="ids"]');
  function updateBulkBar() {
    const bar = $("#bulk-bar");
    if (!bar) return;
    const boxes = rowBoxes();
    const n = boxes.filter((b) => b.checked).length;
    bar.hidden = n === 0;
    $("#bulk-count").textContent = `${n} selected`;
    const all = $("#select-all");
    all.checked = n > 0 && n === boxes.length;
    all.indeterminate = n > 0 && n < boxes.length;
  }
  on("change", '#rows input[name="ids"]', updateBulkBar);
  on("change", "#select-all", (_, all) => {
    rowBoxes().forEach((b) => { b.checked = all.checked; });
    updateBulkBar();
  });
  function clearSelection() {
    rowBoxes().forEach((b) => { b.checked = false; });
    const select = $("#bulk-status");
    if (select) select.value = "";
    updateBulkBar();
  }
  on("click", "[data-clear-selection]", clearSelection);
  document.addEventListener("selection-cleared", clearSelection);

  // Highlight the row of the ticket open in the panel.
  function markOpenRow() {
    const id = $("#ticket-panel")?.dataset.ticketId;
    $$("#rows tr[data-id]").forEach((tr) => tr.classList.toggle("is-open", tr.dataset.id === id));
  }

  // ── live character counters, and Send disabled while the reply is empty ──
  function updateCounter(field) {
    const counter = document.getElementById(field.dataset.counter);
    const length = field.value.trim().length;
    if (counter) {
      counter.textContent = `${length}/${field.dataset.max}`;
      counter.classList.toggle("text-danger", length > Number(field.dataset.max));
    }
    const send = field.form?.querySelector("[data-needs-text]");
    if (send) send.disabled = length === 0;
  }
  on("input", "[data-counter]", (_, field) => updateCounter(field));

  function resetForm(form) {
    form.reset();
    $$("[data-counter]", form).forEach(updateCounter);
  }

  // ── toasts (Bootstrap) and anything else that arrives in a swap ───────
  htmx.onLoad((root) => {
    $$(".toast", root.parentElement || root).forEach((el) => {
      if (el.dataset.started) return;
      el.dataset.started = "1";
      el.addEventListener("hidden.bs.toast", () => (el.parentElement.id === "toasts" ? el : el.parentElement).remove());
      bootstrap.Toast.getOrCreateInstance(el).show();
    });
    $$("[data-counter]", root.parentElement || root).forEach(updateCounter);
    updateBulkBar();
    markOpenRow();
  });

  // The export job finished: download the file it produced.
  document.addEventListener("helpdesk:download", (e) => { window.location.assign(e.detail.url); });

  // ── New ticket dialog ────────────────────────────────────────────────
  const dialog = () => $("#new-ticket");
  document.addEventListener("ticket-created", () => bootstrap.Modal.getInstance(dialog())?.hide());
  document.addEventListener("shown.bs.modal", (e) => { if (e.target.id === "new-ticket") $("#nt-subject").focus(); });
  document.addEventListener("hidden.bs.modal", (e) => {
    if (e.target.id !== "new-ticket") return;
    const form = $("#new-ticket-form");
    resetForm(form);
    $$(".field-error", form).forEach((el) => { el.textContent = ""; });
    $("#nt-file-list").replaceChildren();
    closeListbox();
  });

  // Customer combobox: htmx fetches the options, this handles choosing one.
  const listbox = () => $("#nt-customer-list");
  function openListbox() {
    listbox().classList.add("show");
    $("#nt-customer").setAttribute("aria-expanded", "true");
  }
  function closeListbox() {
    listbox()?.classList.remove("show");
    const input = $("#nt-customer");
    input?.setAttribute("aria-expanded", "false");
    input?.removeAttribute("aria-activedescendant");
  }
  function chooseCustomer(option) {
    $("#nt-customer").value = option.dataset.name;
    $("#nt-customer-id").value = option.dataset.id;
    $("#nt-email").value = option.dataset.email;
    $("#nt-customer-error").textContent = "";
    closeListbox();
  }
  document.addEventListener("htmx:afterSwap", (e) => {
    if (e.target.id === "nt-customer-list" && document.activeElement?.id === "nt-customer") openListbox();
    if (e.target.id === "panel-slot") markOpenRow();
  });
  on("input", "#nt-customer", () => { $("#nt-customer-id").value = ""; });
  on("focusout", "#nt-customer", () => setTimeout(closeListbox, 150));
  on("mousedown", ".combobox-option", (e) => e.preventDefault()); // keep focus in the input
  on("click", ".combobox-option", (_, option) => chooseCustomer(option));
  on("keydown", "#nt-customer", (e, input) => {
    const options = $$(".combobox-option", listbox());
    const current = options.findIndex((o) => o.id === input.getAttribute("aria-activedescendant"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!options.length) return;
      openListbox();
      const next = options[(current + (e.key === "ArrowDown" ? 1 : -1) + options.length) % options.length];
      options.forEach((o) => o.setAttribute("aria-selected", String(o === next)));
      input.setAttribute("aria-activedescendant", next.id);
      next.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" && listbox().classList.contains("show")) {
      e.preventDefault();
      if (options[current] || options.length === 1) chooseCustomer(options[current] || options[0]);
    } else if (e.key === "Escape" && listbox().classList.contains("show")) {
      e.stopPropagation(); // close the list, not the dialog
      closeListbox();
    }
  });

  // Attachments: drop zone + file picker, with the 5 MB check shown at once.
  const MAX_FILE = 5 * 1024 * 1024;
  function showFiles(input) {
    const list = $("#nt-file-list");
    list.replaceChildren(...Array.from(input.files).map((file) => {
      const li = document.createElement("li");
      const big = file.size > MAX_FILE;
      li.className = big ? "is-invalid" : "";
      li.innerHTML = `<i class="bi bi-${big ? "exclamation-circle" : "file-earmark"}" aria-hidden="true"></i>`;
      li.append(` ${file.name} `, Object.assign(document.createElement("span"), {
        className: "text-body-secondary small",
        textContent: big ? "File is too large (max 5 MB)" : `${(file.size / 1024).toFixed(1)} KB`,
      }));
      return li;
    }));
    $("#nt-files-error").textContent = "";
  }
  on("change", "#nt-files", (_, input) => showFiles(input));
  on("dragover", "[data-dropzone]", (e, zone) => { e.preventDefault(); zone.classList.add("is-over"); });
  on("dragleave", "[data-dropzone]", (_, zone) => zone.classList.remove("is-over"));
  on("drop", "[data-dropzone]", (e, zone) => {
    e.preventDefault();
    zone.classList.remove("is-over");
    const input = $("#nt-files");
    const merged = new DataTransfer();
    [...input.files, ...e.dataTransfer.files].forEach((f) => merged.items.add(f));
    input.files = merged.files;
    showFiles(input);
  });

  // ── board: drag a card to another column ──────────────────────────────
  on("dragstart", ".board-card", (e, card) => {
    e.dataTransfer.setData("text/plain", card.dataset.id);
    e.dataTransfer.effectAllowed = "move";
    card.classList.add("is-dragging");
  });
  on("dragend", ".board-card", (_, card) => card.classList.remove("is-dragging"));
  on("dragover", ".board-col", (e, col) => { e.preventDefault(); col.classList.add("is-over"); });
  on("dragleave", ".board-col", (e, col) => { if (!col.contains(e.relatedTarget)) col.classList.remove("is-over"); });
  on("drop", ".board-col", (e, col) => {
    e.preventDefault();
    col.classList.remove("is-over");
    const id = e.dataTransfer.getData("text/plain");
    const card = $(`.board-card[data-id="${CSS.escape(id)}"]`);
    if (!card || card.closest(".board-col") === col) return;
    $(".board-cards", col).prepend(card); // move it at once; the server response confirms
    htmx.ajax("POST", `/tickets/${id}/move`, {
      target: "#board", swap: "morph:outerHTML",
      values: { status: col.dataset.status, q: $("#board").dataset.q },
    });
  });

  return {
    loadedRows: () => $$("#rows tr[data-id]").length,
    resetForm,
  };
})();
