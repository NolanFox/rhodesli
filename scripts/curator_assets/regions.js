"use strict";

const regionForm = document.querySelector("[data-region-picker]");
if (regionForm) {
  const scan = regionForm.querySelector(".region-scan");
  const draft = regionForm.querySelector("[data-region-draft]");
  const names = ["x1", "y1", "x2", "y2"];
  const fields = names.map((name) => regionForm.elements.namedItem(name));
  const width = Number(regionForm.elements.namedItem("width").value);
  const height = Number(regionForm.elements.namedItem("height").value);
  let start = null;

  function pixel(event, rect) {
    const x = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
    const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
    return [x * width, y * height];
  }

  function paint(box) {
    const [left, top, right, bottom] = box;
    draft.hidden = !box.every(Number.isFinite) || !(0 <= left && left < right && right <= width &&
                                                  0 <= top && top < bottom && bottom <= height);
    if (draft.hidden) return;
    draft.style.left = `${left / width * 100}%`;
    draft.style.top = `${top / height * 100}%`;
    draft.style.width = `${(right - left) / width * 100}%`;
    draft.style.height = `${(bottom - top) / height * 100}%`;
  }

  const readFields = () => paint(fields.map((field) => field.valueAsNumber));
  const rectangle = ([x1, y1], [x2, y2]) => [
    Math.floor(Math.min(x1, x2)), Math.floor(Math.min(y1, y2)),
    Math.ceil(Math.max(x1, x2)), Math.ceil(Math.max(y1, y2)),
  ];
  fields.forEach((field) => field.addEventListener("input", readFields));
  scan.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary || event.button !== 0 || !scan.complete || !scan.naturalWidth) return;
    const rect = scan.getBoundingClientRect();
    start = { pointer: event.pointerId, x: event.clientX, y: event.clientY, pixel: pixel(event, rect) };
    scan.setPointerCapture(event.pointerId);
  });
  scan.addEventListener("pointermove", (event) => {
    if (start?.pointer === event.pointerId) {
      paint(rectangle(start.pixel, pixel(event, scan.getBoundingClientRect())));
    }
  });
  scan.addEventListener("pointerup", (event) => {
    if (start?.pointer !== event.pointerId) return;
    if (Math.abs(event.clientX - start.x) >= 3 && Math.abs(event.clientY - start.y) >= 3) {
      const box = rectangle(start.pixel, pixel(event, scan.getBoundingClientRect()));
      fields.forEach((field, index) => { field.value = box[index]; });
    }
    start = null;
    readFields();
  });
  scan.addEventListener("lostpointercapture", () => { start = null; readFields(); });
  readFields();
}
