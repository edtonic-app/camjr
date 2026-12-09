/* Boxes are only as tall as what is in them, and open out smoothly as they fill (0.31.0). */
"use strict";
(() => {
  const BOXES = ".card, .ex-picked, .learned";
  if (!window.ResizeObserver || !document.body.animate) return;
  const heights = new WeakMap(), still = matchMedia("(prefers-reduced-motion: reduce)");
  // the change is made on the next frame, never inside the observer (the browser reports that as an error)
  const sizes = new ResizeObserver((list) => requestAnimationFrame(() => list.forEach(({ target: box }) => {
    if (box.growing || !box.isConnected) return;
    const now = box.offsetHeight, was = heights.get(box);
    heights.set(box, now);
    if (still.matches || !now || was === undefined || Math.abs(now - was) < 12) return;   // new, hidden or barely changed
    const overflow = box.style.overflow;
    box.growing = true; box.style.overflow = "hidden";
    const done = () => { box.style.overflow = overflow; box.growing = false; heights.set(box, box.offsetHeight); };
    const move = box.animate([{ height: was + "px" }, { height: now + "px" }], { duration: 260, easing: "ease-out" });
    move.onfinish = done; move.oncancel = done;
  })));
  const watch = (root) => { if (root.matches && root.matches(BOXES)) sizes.observe(root); if (root.querySelectorAll) root.querySelectorAll(BOXES).forEach((b) => sizes.observe(b)); };
  watch(document.body);
  new MutationObserver((list) => list.forEach((m) => m.addedNodes.forEach(watch))).observe(document.body, { childList: true, subtree: true });
})();
