const pane = document.querySelector('#window');
if (pane) {
  const canvas = document.querySelector('#canvas');
  const photo = canvas.querySelector('img');
  let scale = 1, drag;
  function zoom(factor) {
    const x = canvas.offsetWidth <= pane.clientWidth ? 0.5 : (pane.scrollLeft + pane.clientWidth / 2) / canvas.offsetWidth;
    const y = canvas.offsetHeight <= pane.clientHeight ? 0.5 : (pane.scrollTop + pane.clientHeight / 2) / canvas.offsetHeight;
    scale = factor ? Math.min(10, Math.max(1, scale * factor)) : 1;
    const fit = Math.min(pane.clientWidth, parseFloat(getComputedStyle(pane).maxHeight) * photo.width / photo.height);
    canvas.style.width = fit * scale + 'px';
    pane.scrollLeft = x * canvas.offsetWidth - pane.clientWidth / 2;
    pane.scrollTop = y * canvas.offsetHeight - pane.clientHeight / 2;
    for (const box of canvas.querySelectorAll('.box')) {
      box.classList.toggle('at-top', box.offsetTop < 20);
    }
    document.querySelector('output').textContent = Math.round(100 * scale) + '%';
  }
  for (const button of document.querySelectorAll('[data-zoom]')) {
    button.onclick = () => zoom(Number(button.dataset.zoom));
  }
  const toggle = document.querySelector('#toggle-boxes');
  function showBoxes(visible) {
    toggle.textContent = visible ? 'Hide boxes' : 'Show boxes';
    toggle.setAttribute('aria-pressed', String(visible));
    for (const box of canvas.querySelectorAll('.box')) box.hidden = !visible;
  }
  if (toggle) toggle.onclick = () => showBoxes(toggle.getAttribute('aria-pressed') !== 'true');
  for (const button of document.querySelectorAll('[data-locate]')) {
    button.onclick = () => {
      showBoxes(true);
      const target = canvas.querySelector('[data-record="' + button.dataset.locate + '"]');
      for (const box of canvas.querySelectorAll('.box')) box.classList.toggle('active', box === target);
      for (const face of document.querySelectorAll('.face')) face.classList.toggle('selected', face.contains(button));
      zoom(0);
      zoom(Math.min(pane.clientWidth / target.offsetWidth, pane.clientHeight / target.offsetHeight) * 0.45);
      pane.scrollLeft = target.offsetLeft + (target.offsetWidth - pane.clientWidth) / 2;
      pane.scrollTop = target.offsetTop + (target.offsetHeight - pane.clientHeight) / 2;
      pane.scrollIntoView({block: 'nearest'});
    };
  }
  pane.onpointerdown = e => {
    if (e.pointerType === 'touch') return;
    pane.setPointerCapture(e.pointerId);
    drag = [e.clientX + pane.scrollLeft, e.clientY + pane.scrollTop];
  };
  pane.onpointermove = e => {
    if (drag) pane.scrollTo(drag[0] - e.clientX, drag[1] - e.clientY);
  };
  pane.onlostpointercapture = () => { drag = null; };
  window.addEventListener('resize', () => zoom(1));
  zoom(0);
}
