// SPDX-License-Identifier: MIT
// Copyright (C) 2026 Abhishek Sengar

const COPIED_LABEL_DURATION_MS = 1600;
const ACTIVE_SECTION_OFFSET_PX = 140;

const CSS_TOKEN_PATTERNS = [
  ['comment', /\/\*[\s\S]*?\*\//y],
  ['string', /"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'/y],
  ['at', /@[a-zA-Z-]+/y],
  ['important', /!important/y],
  ['custom', /--[a-zA-Z0-9_-]+/y],
  ['function', /[a-zA-Z-]+(?=\()/y],
  ['number', /-?(?:\d+\.?\d*|\.\d+)(?:%|[a-zA-Z]+)?/y],
  ['property', /[a-zA-Z-]+(?=:\s)/y],
];

document.querySelectorAll('.docs-article .code-window').forEach((codeWindow) => {
  const code = codeWindow.querySelector('pre code');
  if (!code) return;
  if (isCss(codeWindow)) highlightCss(code);
  addCopyButton(codeWindow, code.textContent);
});

trackActiveSection(document.querySelectorAll('.docs-toc-list a[href^="#"]'));

function isCss(codeWindow) {
  const label = codeWindow.querySelector('.code-window-bar small');
  return label && label.textContent.trim() === 'CSS';
}

function highlightCss(code) {
  const source = code.textContent;
  const fragments = [];
  let plainStart = 0;
  let position = 0;
  while (position < source.length) {
    const token = matchTokenAt(source, position);
    if (!token) {
      position += 1;
      continue;
    }
    fragments.push(escapeHtml(source.slice(plainStart, position)));
    fragments.push(`<span class="tok-${token.kind}">${escapeHtml(token.text)}</span>`);
    position += token.text.length;
    plainStart = position;
  }
  fragments.push(escapeHtml(source.slice(plainStart)));
  code.innerHTML = fragments.join('');
}

function matchTokenAt(source, position) {
  const previousCharacter = source[position - 1] || ' ';
  const startsWord = !/[a-zA-Z0-9_-]/.test(previousCharacter);
  for (const [kind, pattern] of CSS_TOKEN_PATTERNS) {
    if (!startsWord && kind !== 'comment' && kind !== 'string') continue;
    pattern.lastIndex = position;
    const match = pattern.exec(source);
    if (match) return { kind, text: match[0] };
  }
  return null;
}

function escapeHtml(text) {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function addCopyButton(codeWindow, text) {
  const bar = codeWindow.querySelector('.code-window-bar');
  if (!bar || !navigator.clipboard) return;
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'code-copy';
  button.textContent = 'Copy';
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = 'Copied';
    } catch {
      button.textContent = 'Press Ctrl+C';
    }
    setTimeout(() => { button.textContent = 'Copy'; }, COPIED_LABEL_DURATION_MS);
  });
  bar.append(button);
}

function trackActiveSection(tocLinks) {
  const sections = [...tocLinks]
    .map((link) => ({ link, section: document.getElementById(decodeURIComponent(link.hash.slice(1))) }))
    .filter((entry) => entry.section);
  if (!sections.length) return;
  let frameRequested = false;
  const updateActiveLink = () => {
    frameRequested = false;
    const passed = sections.filter((entry) => entry.section.getBoundingClientRect().top <= ACTIVE_SECTION_OFFSET_PX);
    const active = passed.length ? passed[passed.length - 1] : sections[0];
    sections.forEach((entry) => {
      if (entry === active) entry.link.setAttribute('aria-current', 'location');
      else entry.link.removeAttribute('aria-current');
    });
  };
  window.addEventListener('scroll', () => {
    if (frameRequested) return;
    frameRequested = true;
    requestAnimationFrame(updateActiveLink);
  }, { passive: true });
  updateActiveLink();
}
