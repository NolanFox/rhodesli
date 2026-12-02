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

// Follow the existing same-origin pages sequentially and keep previously found print sources in view.
const scanNext = document.querySelector("[data-scan-next]");
if (scanNext) {
  const button = document.querySelector("[data-scan-continue]");
  const results = document.querySelector("[data-scan-results]");
  const progress = document.querySelector("[data-scan-progress]");
  let controller;
  button.hidden = false;
  scanNext.hidden = true;
  button.addEventListener("click", async () => {
    if (controller) {
      controller.abort();
      return;
    }
    controller = new AbortController();
    button.textContent = "Pause search";
    try {
      while (scanNext.hasAttribute("href")) {
        const response = await fetch(scanNext.href, {signal: controller.signal});
        if (!response.ok) {
          if (response.status === 409) {
            progress.textContent = "The collection changed. Restart the scan search to include its current photos.";
            const restart = new URL(scanNext.href);
            restart.searchParams.delete("offset");
            restart.searchParams.delete("catalog");
            scanNext.href = restart;
            scanNext.textContent = "Restart search";
            scanNext.hidden = false;
            button.hidden = true;
            return;
          }
          throw new Error("Search page unavailable");
        }
        const doc = new DOMParser().parseFromString(await response.text(), "text/html");
        const nextProgress = doc.querySelector("[data-scan-progress]");
        const nextResults = doc.querySelector("[data-scan-results]");
        if (!nextResults || !nextProgress ||
            Number(nextProgress.dataset.checked) <= Number(progress.dataset.checked)) {
          throw new Error("Search page changed");
        }
        for (const card of nextResults.querySelectorAll(":scope > .panel")) {
          results.querySelector(":scope > p")?.remove();
          results.append(card);
        }
        progress.dataset.checked = nextProgress.dataset.checked;
        progress.textContent = nextProgress.textContent;
        const next = doc.querySelector("[data-scan-next]");
        if (next) scanNext.href = next.getAttribute("href");
        else scanNext.removeAttribute("href");
      }
      button.hidden = true;
    } catch (error) {
      if (error.name !== "AbortError") {
        progress.textContent += " Search paused. You can retry.";
      }
    } finally {
      controller = null;
      button.textContent = "Continue searching";
    }
  });
}
