// Motion for the explainer. Everything here is progressive: the page is complete and readable
// without it, it uses only transform and opacity, and prefers-reduced-motion turns it off.

const reduce = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// The blocks that reveal as they scroll into view. Charts inside them draw on the same signal.
const REVEAL = 'main .page-head, main .panel, main .band, main .toolbar, main > .chips, main > .flag, main > .note';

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
