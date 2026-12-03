async () => {
  const notes = [];
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const timeout = (p, ms) => Promise.race([p, sleep(ms)]);

  // Normalise lazy/srcset/blob images while the source page is still alive.
  for (const img of document.querySelectorAll('img')) {
    try {
      const lazy = img.getAttribute('data-src') || img.getAttribute('data-original') ||
                   img.getAttribute('data-lazy-src');
      if (lazy && (!img.getAttribute('src') || /^data:image\/(gif|svg)/.test(img.src))) {
        img.setAttribute('src', lazy);
      }
      if (img.hasAttribute('loading')) img.setAttribute('loading', 'eager');
      if (!img.src && img.srcset) {
        const first = img.srcset.split(',').map(s => s.trim().split(/\s+/)[0]).filter(Boolean).pop();
        if (first) img.setAttribute('src', first);
      }
      const src = img.currentSrc || img.src;
      if (src && src.startsWith('blob:')) {
        const resp = await fetch(src);
        const blob = await resp.blob();
        const data = await new Promise((resolve, reject) => {
          const fr = new FileReader();
          fr.onload = () => resolve(fr.result);
          fr.onerror = reject;
          fr.readAsDataURL(blob);
        });
        img.setAttribute('src', data);
      }
      if (img.decode) await timeout(img.decode().catch(() => {}), 3000);
    } catch (e) {
      notes.push('An image could not be prepared.');
    }
  }

  // Canvases cannot be cloned; turn them into images now.
  for (const canvas of [...document.querySelectorAll('canvas')]) {
    try {
      const url = canvas.toDataURL('image/png');
      const img = document.createElement('img');
      img.setAttribute('src', url);
      img.setAttribute('class', 'diagram');
      img.setAttribute('data-c2p-canvas', '1');
      img.setAttribute('alt', canvas.getAttribute('aria-label') || 'Chart');
      if (canvas.id) img.id = canvas.id + '-image';
      canvas.replaceWith(img);
    } catch (e) {
      notes.push('A canvas could not be captured; it may be tainted.');
    }
  }

  // Tag Mermaid source vs already-rendered SVG.
  for (const code of document.querySelectorAll('pre code')) {
    const cls = (code.getAttribute('class') || '').toLowerCase();
    if (cls.includes('language-mermaid') || cls.includes('lang-mermaid')) {
      const pre = code.closest('pre');
      if (pre) {
        pre.setAttribute('data-c2p-mermaid-source', '1');
        pre.setAttribute('data-c2p-mermaid', code.textContent || '');
      }
    }
  }
  for (const el of document.querySelectorAll('.mermaid, [class*="mermaid"]')) {
    if (el.querySelector('svg')) {
      el.setAttribute('data-c2p-diagram', 'mermaid');
    } else if (!el.closest('pre')) {
      el.setAttribute('data-c2p-mermaid-source', '1');
      el.setAttribute('data-c2p-mermaid', el.textContent || '');
    }
  }

  // Mark other visual blocks for screenshot fallback / styling.
  const visual = 'diagram, chart, graph, plot, mermaid, plantuml, flowchart, mindmap, sequence';
  for (const el of document.querySelectorAll('[role="img"], [aria-label], [data-testid], [class]')) {
    const label = ((el.getAttribute('aria-label') || '') + ' ' +
                   (el.getAttribute('data-testid') || '') + ' ' +
                   (el.getAttribute('class') || '')).toLowerCase();
    if (visual.split(', ').some(k => label.includes(k)) && !el.closest('button, nav')) {
      if (el.querySelector('svg, canvas, img') || /diagram|chart|graph|plot/.test(label)) {
        el.setAttribute('data-c2p-visual', '1');
      }
    }
  }

  return notes;
}
