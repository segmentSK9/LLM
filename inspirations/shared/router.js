/* Tiny hash router shared by the mockups: <section data-page="week"> … ; links href="#week".
   Without script every page stays visible, stacked. */
(function () {
  document.documentElement.classList.add('js');
  function show() {
    const pages = [...document.querySelectorAll('[data-page]')];
    const id = (location.hash || '#week').slice(1);
    const target = pages.find(p => p.dataset.page === id) ? id : pages[0].dataset.page;
    pages.forEach(p => { p.hidden = p.dataset.page !== target; });
    document.querySelectorAll('[data-nav]').forEach(a => {
      if (a.getAttribute('href') === '#' + target) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
    window.scrollTo(0, 0);
  }
  window.addEventListener('hashchange', show);
  window.addEventListener('DOMContentLoaded', show);
  // Segmented controls and toggles: purely visual state in the mockups.
  document.addEventListener('click', e => {
    const seg = e.target.closest('[data-seg] button');
    if (seg) {
      seg.parentElement.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b === seg));
      const f = seg.dataset.filter, grid = document.querySelector(seg.parentElement.dataset.seg);
      if (grid && f !== undefined) grid.querySelectorAll('[data-cat]').forEach(el => { el.hidden = f !== 'all' && el.dataset.cat !== f; });
    }
    const sw = e.target.closest('[role="switch"]');
    if (sw) sw.setAttribute('aria-checked', sw.getAttribute('aria-checked') !== 'true');
  });
})();
