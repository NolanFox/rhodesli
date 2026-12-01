"use strict";

(() => {
  const form = document.querySelector(".handwriting-form");
  if (!form) return;
  const scan = form.querySelector(".region-scan");
  const preview = form.querySelector("[data-inspection]");
  const status = form.querySelector("[data-preview-status]");
  const inspect = form.querySelector("[data-inspect]");
  const zoom = form.querySelector("[data-zoom]");
  const contrast = form.querySelector("[data-contrast]");
  const canvas = form.querySelector("[data-crop]");
  const literal = form.elements.namedItem("verbatim");
  const names = ["x1", "y1", "x2", "y2"];
  const fields = names.map((name) => form.elements.namedItem(name));
  let crop, turns = 0, area = "", attempt = 0;

  const fieldArea = () => fields.map((field) => field.value).join(",");
  function paintCrop() {
    if (!crop) return;
    const sideways = turns % 2;
    canvas.width = sideways ? crop.naturalHeight : crop.naturalWidth;
    canvas.height = sideways ? crop.naturalWidth : crop.naturalHeight;
    const context = canvas.getContext("2d");
    context.translate(canvas.width / 2, canvas.height / 2);
    context.rotate(turns * Math.PI / 2);
    context.drawImage(crop, -crop.naturalWidth / 2, -crop.naturalHeight / 2);
    canvas.style.width = {fit: "100%", fit2: "200%"}[zoom.value] ?? `${canvas.width * Number(zoom.value)}px`;
    canvas.style.filter = `contrast(${contrast.value})`;
  }

  function compareArea() {
    if (!area || area === fieldArea()) return;
    attempt++;
    area = "";
    crop = null;
    preview.hidden = true;
    status.textContent = "The selected area changed. Preview it again to inspect the current bounds.";
  }
  fields.forEach((field) => field.addEventListener("input", compareArea));
  scan.addEventListener("pointerup", () => queueMicrotask(compareArea));

  inspect.addEventListener("click", async () => {
    const [left, top, right, bottom] = fields.map((field) => field.valueAsNumber);
    if (!fields.every((field) => field.validity.valid) || !(left < right && top < bottom)) {
      status.textContent = "Choose a valid rectangle inside the displayed scan.";
      form.querySelector("fieldset input").focus();
      return;
    }
    const url = new URL(scan.src);
    names.forEach((name, index) => url.searchParams.set(name, fields[index].value));
    const selectedArea = fieldArea(), currentAttempt = ++attempt;
    area = selectedArea;
    preview.hidden = true;
    status.textContent = "Preparing the selected area…";
    try {
      const image = new Image();
      image.src = url.href;
      await image.decode();
      if (currentAttempt !== attempt || selectedArea !== fieldArea()) return;
      crop = image;
      turns = 0;
      preview.hidden = false;
      paintCrop();
      status.textContent = `Preview of pixels ${left}, ${top} to ${right}, ${bottom}.`;
    } catch (_) {
      if (currentAttempt === attempt) status.textContent = "The area could not be previewed. Reopen the scan or try another area.";
    }
  });
  inspect.hidden = false;
  zoom.addEventListener("change", paintCrop);
  contrast.addEventListener("change", paintCrop);
  form.querySelector("[data-turn]").addEventListener("click", () => { turns = (turns + 1) % 4; paintCrop(); });
  form.querySelector("[data-reset]").addEventListener("click", () => {
    turns = 0;
    zoom.value = "fit";
    contrast.value = "1";
    paintCrop();
  });
  form.querySelectorAll("[data-insert]").forEach((button) => button.addEventListener("click", () => {
    const start = literal.selectionStart, end = literal.selectionEnd;
    const selected = literal.value.slice(start, end);
    const marker = button.dataset.insert === "[?]" && selected ? `[${selected}?]` : button.dataset.insert;
    if (literal.value.length + marker.length - selected.length > literal.maxLength) return;
    literal.setRangeText(marker, start, end, "end");
    literal.focus();
  }));
})();
