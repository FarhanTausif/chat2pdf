() => {
  const vh = window.innerHeight;
  document.querySelectorAll('*').forEach(e => {
    const cs = getComputedStyle(e);
    if (cs.position === 'fixed') {
      if (e.getBoundingClientRect().height < vh * 0.9) e.style.display = 'none';
      else e.style.position = 'static';
    } else if (cs.position === 'sticky') e.style.position = 'static';
    if (/(auto|scroll)/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 20) {
      e.style.height = 'auto'; e.style.maxHeight = 'none'; e.style.overflow = 'visible';
    }
  });
  document.documentElement.style.height = 'auto';
  document.body.style.height = 'auto';
  document.documentElement.style.overflow = 'visible';
  document.body.style.overflow = 'visible';
  document.querySelectorAll('textarea, [contenteditable="true"], [role="dialog"], [class*="cookie" i]').forEach(e => {
    const f = e.closest('form') || e;
    f.style.display = 'none';
  });
}
