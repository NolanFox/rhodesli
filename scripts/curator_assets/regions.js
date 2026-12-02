"use strict";

const regionForm = document.querySelector("[data-region-picker]");
if (regionForm) {
  const scan = regionForm.querySelector(".region-scan");
  const draft = regionForm.querySelector("[data-region-draft]");
  const names = ["x1", "y1", "x2", "y2"];
  const fields = names.map((name) => regionForm.elements.namedItem(name));
  const width = Number(regionForm.elements.namedItem("width").value);
  const height = Number(regionForm.elements.namedItem("height").value);
  const detail = regionForm.querySelector("[data-hint-detail]");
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
    if (detail) {
      const ctx = detail.getContext("2d");
      ctx.clearRect(0, 0, detail.width, detail.height);
      if (!draft.hidden && scan.complete && scan.naturalWidth) {
        const w = right - left, h = bottom - top;
        const scale = Math.min(detail.width / w, detail.height / h);
        ctx.drawImage(scan, left * scan.naturalWidth / width, top * scan.naturalHeight / height,
                      w * scan.naturalWidth / width, h * scan.naturalHeight / height,
                      (detail.width - w * scale) / 2, (detail.height - h * scale) / 2, w * scale, h * scale);
      }
    }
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
  scan.addEventListener("load", readFields);
  readFields();
}

const hintStatus = document.querySelector("[data-hint-status]");
if (hintStatus) {
  // Update only this message and link. Preserve the curator's active draft, focus and scroll.
  const message = document.querySelector("[data-hint-message]");
  const controller = new AbortController();
  window.addEventListener("pagehide", () => controller.abort(), {once: true});
  const deadline = Date.now() + 5 * 60 * 1000;
  async function checkHints() {
    if (controller.signal.aborted || Date.now() >= deadline) return;
    try {
      const response = await fetch(hintStatus.dataset.hintStatus, {signal: controller.signal, cache: "no-store"});
      if (!response.ok) return;
      const result = await response.json();
      if (result.state === "running") {
        window.setTimeout(checkHints, 3500);
      } else if (result.state === "ready") {
        message.textContent = result.remaining ? `Possible faces ready (${result.remaining}).` : "No rectangles are waiting for review.";
        const url = new URL(hintStatus.href);
        if (result.first) url.searchParams.set("hint", result.first);
        hintStatus.href = url.href;
        hintStatus.textContent = result.remaining ? "Inspect possible faces" : "View completed pass";
      } else {
        message.textContent = "The pass has ended. Reopen this scan to check its status.";
      }
    } catch {
      // The ordinary status link still works after a restart or a lost connection.
    }
  }
  window.setTimeout(checkHints, 3500);
}
