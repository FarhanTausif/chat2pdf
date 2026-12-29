(provider) => {
  const q = (s, r = document) => { try { return [...r.querySelectorAll(s)]; } catch (e) { return []; } };
  const U = el => ({role: 'user', el}), A = el => ({role: 'assistant', el});
  const notes = [];
  const spec = /*__PROVIDER_SPEC__*/;

  const generic = () => {
    const tries = [
      () => (spec.chatgpt ? spec.chatgpt(q, U, A) : []),
      () => [
        ...q('[data-role="user"], [data-message-role="user"], [data-testid*="user-message"], [class*="user-message" i], [class*="UserMessage"], [class*="human-message" i], [class*="query-text" i]').map(U),
        ...q('[data-role="assistant"], [data-message-role="assistant"], [data-testid*="assistant-message"], [data-testid*="bot-message"], [class*="assistant-message" i], [class*="AssistantMessage"], [class*="bot-message" i], [class*="ai-message" i], [class*="response-message" i], [class*="markdown-body"], .markdown, .prose').map(A)],
    ];
    for (const t of tries) { const r = t(); if (r.length >= 2) return r; }
    return [];
  };

  let items = (spec[provider] ? spec[provider](q, U, A) : []);
  if (!items.length) items = generic();
  items = items.filter(i => i.el);
  items = items.filter((i, k) => items.findIndex(o => o.el === i.el) === k);        // unique
  items = items.filter(i => !items.some(o => o.el !== i.el && i.el.contains(o.el))); // innermost
  items.sort((a, b) => (a.el.compareDocumentPosition(b.el) & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1);

  // Clone including open shadow roots, and replace canvases that prepare.js missed.
  const cloneDeep = (node) => {
    if (node.nodeType === Node.TEXT_NODE || node.nodeType !== Node.ELEMENT_NODE) {
      return node.cloneNode(true);
    }
    if (node.tagName && node.tagName.toLowerCase() === 'canvas') {
      try {
        const url = node.toDataURL('image/png');
        const img = document.createElement('img');
        img.src = url;
        img.className = 'diagram';
        img.setAttribute('data-c2p-canvas', '1');
        img.setAttribute('alt', 'Chart');
        return img;
      } catch (e) {
        notes.push('A canvas could not be captured (tainted or empty).');
        const miss = document.createElement('span');
        miss.className = 'c2p-missing';
        miss.textContent = '[canvas could not be captured]';
        return miss;
      }
    }
    const c = node.cloneNode(false);
    if (node.shadowRoot) {
      for (const child of node.shadowRoot.childNodes) c.appendChild(cloneDeep(child));
    }
    for (const child of node.childNodes) c.appendChild(cloneDeep(child));
    return c;
  };

  const tex = (node, t, display) => {
    const s = document.createElement('span'); s.className = 'tex';
    s.textContent = display ? '\\[' + t + '\\]' : '\\(' + t + '\\)'; node.replaceWith(s);
  };
  const out = [];
  for (const it of items) {
    const c = cloneDeep(it.el);
    const ann = n => n.querySelector('annotation[encoding="application/x-tex"]');
    c.querySelectorAll('.katex-display').forEach(n => { const a = ann(n); if (a) tex(n, a.textContent, true); });
    c.querySelectorAll('.katex').forEach(n => { const a = ann(n); if (a) tex(n, a.textContent, false); });
    c.querySelectorAll('[data-math]').forEach(n =>
      tex(n, n.getAttribute('data-math'), n.classList.contains('math-block') || n.tagName === 'DIV'));
    c.querySelectorAll('img').forEach(i => {
      try { i.setAttribute('src', i.currentSrc || i.src); } catch (e) {}
    });
    c.querySelectorAll('a').forEach(a => { try { a.setAttribute('href', a.href); } catch (e) {} });
    if (!(c.textContent || '').trim() && !c.querySelector('img, svg, canvas')) continue;
    out.push({role: it.role, html: c.innerHTML});
  }
  const og = document.querySelector('meta[property="og:title"]');
  // Prefer document.title (real chat name) over og:title (generic share-shell text).
  // ChatGPT share pages set og:title="Check out this chat" while document.title has the actual name.
  // Deepseek: document.title="DeepSeek - Into the Unknown", og:title="Shared Conversation - DeepSeek".
  // Claude: document.title="Claude", og:title="Claude".
  return {title: (document.title && document.title.trim()) || (og && og.content) || '', messages: out, notes};
}
