async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const els = [document.scrollingElement, ...[...document.querySelectorAll('*')].filter(e =>
    e.scrollHeight > e.clientHeight + 50 && /(auto|scroll)/.test(getComputedStyle(e).overflowY))];
  for (const e of els.slice(0, 12)) {
    let last = -1;
    for (let i = 0; i < 80; i++) {
      e.scrollTop = e.scrollHeight;
      await sleep(110);
      if (e.scrollHeight === last) break;
      last = e.scrollHeight;
    }
    e.scrollTop = 0;
  }
}
