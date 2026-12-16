// Motion for the explainer. Everything here is progressive: the page is complete and readable
// without it, it uses only transform and opacity, and prefers-reduced-motion turns it off.

const reduce = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// The blocks that reveal as they scroll into view. Charts inside them draw on the same signal.
const REVEAL = 'main .page-head, main .numbered, main .navy-band, main .panel, main .band, main .toolbar, main > .chips, main > .flag, main > .note';

/**
 * Watch the current page's blocks and add `.in` as each enters the viewport. Blocks that enter
 * together get a short stagger (--d), so a screen assembles top to bottom rather than all at once.
 * Returns a cleanup function.
 */
export function revealOnScroll(root = document) {
  const els = [...root.querySelectorAll(REVEAL)];
  els.forEach((el) => el.classList.add('reveal'));
  if (reduce() || !('IntersectionObserver' in window)) {
    els.forEach((el) => el.classList.add('in'));
    return () => {};
  }
  const io = new IntersectionObserver(
    (entries) => {
      entries
        .filter((e) => e.isIntersecting)
        .forEach((e, i) => {
          e.target.style.setProperty('--d', `${Math.min(i, 5) * 70}ms`);
          e.target.classList.add('in');
          io.unobserve(e.target);
        });
    },
    { rootMargin: '0px 0px -8% 0px', threshold: 0.08 },
  );
  els.forEach((el) => io.observe(el));
  return () => io.disconnect();
}

/** Re-run reveals for blocks added later (a new month's figures, a new chat answer). */
export function revealNew(root) {
  root?.querySelectorAll?.(REVEAL).forEach((el) => {
    if (!el.classList.contains('reveal')) el.classList.add('reveal', 'in');
  });
}

/** Change page through a view transition where the browser has one; a plain swap otherwise. */
export function transition(update) {
  if (reduce() || !document.startViewTransition) {
    update();
    return;
  }
  const vt = document.startViewTransition(update);
  // A quick second click skips the running transition; that is expected, not an error.
  const quiet = () => {};
  vt.ready.catch(quiet);
  vt.finished.catch(quiet);
  vt.updateCallbackDone.catch(quiet);
}

/**
 * Cards inside `stage` turn a little toward the pointer, with a soft glare that follows it.
 * Wide screens with a fine pointer only; nothing moves with reduced motion. Returns a cleanup.
 */
export function tilt(stage) {
  if (!stage || reduce() || !window.matchMedia('(pointer: fine) and (min-width: 64rem)').matches) return () => {};
  const cards = [...stage.querySelectorAll('[data-depth]')];
  let tx = 0, ty = 0, cx = 0, cy = 0, last = performance.now(), raf = 0;
  const move = (e) => { tx = e.clientX / window.innerWidth - 0.5; ty = e.clientY / window.innerHeight - 0.5; };
  const loop = (t) => {
    const k = 1 - Math.exp(-7 * Math.min(0.05, (t - last) / 1000));
    last = t; cx += (tx - cx) * k; cy += (ty - cy) * k;
    cards.forEach((c) => {
      const d = Number(c.dataset.depth);
      c.style.transform = `rotateY(${cx * 14 * d}deg) rotateX(${-cy * 10 * d}deg) translate3d(${cx * -10 * d}px, ${cy * -8 * d}px, 0)`;
      c.style.setProperty('--gx', `${50 + cx * 120}%`);
      c.style.setProperty('--gy', `${cy * 120}%`);
    });
    raf = requestAnimationFrame(loop);
  };
  window.addEventListener('pointermove', move, { passive: true });
  raf = requestAnimationFrame(loop);
  return () => { window.removeEventListener('pointermove', move); cancelAnimationFrame(raf); cards.forEach((c) => { c.style.transform = ''; }); };
}

/**
 * The words of a statement light up one by one as it scrolls up the screen.
 * Words start dim only once script runs; reduced motion shows them all lit. Returns a cleanup.
 */
export function lightWords(el) {
  if (!el) return () => {};
  if (!el.dataset.split) {
    const walk = (node, em) => [...node.childNodes].flatMap((n) => {
      if (n.nodeType === 3) return n.textContent.split(/(\s+)/).filter(Boolean).map((w) => (/^\s+$/.test(w) ? document.createTextNode(w) : Object.assign(document.createElement('span'), { className: em ? 'wd hl' : 'wd', textContent: w })));
      return walk(n, em || n.nodeName === 'EM');
    });
    const parts = walk(el, false);
    el.replaceChildren(...parts);
    el.dataset.split = '1';
  }
  const words = [...el.querySelectorAll('.wd')];
  const paint = () => {
    const r = el.getBoundingClientRect(), vh = window.innerHeight;
    const p = reduce() ? 1 : Math.min(1, Math.max(0, (vh * 0.85 - r.top) / (vh * 0.55)));
    const n = Math.round(p * words.length);
    words.forEach((w, i) => w.classList.toggle('on', i < n));
  };
  window.addEventListener('scroll', paint, { passive: true });
  window.addEventListener('resize', paint, { passive: true });
  paint();
  return () => { window.removeEventListener('scroll', paint); window.removeEventListener('resize', paint); };
}

/**
 * Figures marked data-count run up from zero when they come into view, then settle on the exact
 * text site.json gave them. The page shows the final text without script or with reduced motion.
 */
export function countUp(root) {
  const els = [...(root?.querySelectorAll('[data-count]') ?? [])];
  if (!els.length || reduce() || !('IntersectionObserver' in window)) return () => {};
  const io = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (!e.isIntersecting) return;
    io.unobserve(e.target);
    const el = e.target, end = Number(el.dataset.count), dp = Number(el.dataset.dp || 0), final = el.textContent, t0 = performance.now();
    if (!Number.isFinite(end)) return;
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / 1400);
      const v = end * (1 - (1 - k) ** 3);
      el.textContent = k < 1 ? v.toFixed(dp).replace('-', '−') : final;
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }), { threshold: 0.5 });
  els.forEach((el) => io.observe(el));
  return () => io.disconnect();
}
