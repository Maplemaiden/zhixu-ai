(() => {
  const boxes = Array.from(document.querySelectorAll('.viewport-box'));
  function resize(box) {
    const width = Number(box.dataset.width);
    const height = Number(box.dataset.height);
    const frame = box.querySelector('iframe');
    const scale = Math.min(1, box.clientWidth / width);
    box.dataset.scaled = 'true';
    box.style.height = `${height * scale}px`;
    frame.style.transform = `scale(${scale})`;
  }
  if ('ResizeObserver' in window) {
    const observer = new ResizeObserver(items => items.forEach(item => resize(item.target)));
    boxes.forEach(box => observer.observe(box));
  } else {
    const update = () => boxes.forEach(resize);
    update();
    window.addEventListener('resize', update);
  }
  document.querySelectorAll('[data-preview]').forEach(button => button.addEventListener('click', () => {
    boxes.forEach(box => { box.querySelector('iframe').src = button.dataset.preview; });
  }));
})();