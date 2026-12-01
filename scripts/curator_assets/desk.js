"use strict";

const importForm = document.querySelector("[data-new-import]");
if (importForm) {
  const existing = importForm.elements.collection_ref;
  const name = importForm.querySelector("[data-new-collection]");
  const reflectCollection = () => {
    name.required = !existing.value;
    name.disabled = Boolean(existing.value);
  };
  existing.addEventListener("change", reflectCollection);
  reflectCollection();
}

for (const form of document.querySelectorAll("[data-new-import], [data-manifest-import]")) {
  const button = form.querySelector("button");
  const status = form.querySelector("[data-import-status]");
  form.addEventListener("submit", () => {
    button.disabled = true;
    status.hidden = false;
  });
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    status.hidden = true;
  });
}

const filters = document.querySelector("[data-filters]");
if (filters) {
  const toggle = filters.querySelector(".filter-toggle");
  const options = filters.querySelector(".filter-options");
  const mobile = matchMedia("(max-width: 660px)");
  toggle.hidden = false;
  options.dataset.collapsed = "";
  toggle.addEventListener("click", () => {
    const collapse = !options.hasAttribute("data-collapsed");
    options.toggleAttribute("data-collapsed", collapse);
    toggle.setAttribute("aria-expanded", String(!collapse));
  });
  filters.elements.collection.addEventListener("change", () => {
    filters.elements.album.value = "";
    filters.elements.branch.value = "";
    if (mobile.matches) filters.requestSubmit();
  });
}

const filing = document.querySelector("[data-filing]");
if (filing) {
  filing.addEventListener("change", (event) => {
    if (event.target.name !== "selected") return;
    const count = filing.querySelectorAll("input[name=selected]:checked").length;
    for (const label of filing.querySelectorAll("[data-filing-count]")) {
      label.textContent = `${count} selected`;
    }
  });
}

document.addEventListener("keydown", (event) => {
  if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (event.target.closest("input, textarea, select, button, summary, [contenteditable]")) return;
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  const link = document.querySelector(event.key === "ArrowLeft" ? "[data-previous]" : "[data-next]");
  if (link) {
    event.preventDefault();
    window.location.assign(link.href);
  }
});
