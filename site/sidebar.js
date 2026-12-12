"use strict";

// Pages remain ordinary hash links. In-page jumps preserve the current form,
// table and disclosure state, including selections that are not in the URL.
function createSectionSidebar() {
  const rail = document.getElementById('section-sidebar');
  const nav = document.getElementById('section-navigation');
  const toggle = document.getElementById('outline-toggle');
  const caption = document.getElementById('outline-location');
  const mobile = matchMedia('(max-width: 960px)');
  let desktopOpen = true, entries = [], active, page, root, pending = false, jumpY, sectionLinks = [];
  try { desktopOpen = localStorage.getItem('marin-outline') !== 'closed'; } catch {}

  function expand(open) {
    toggle.setAttribute('aria-expanded', String(open));
    const name = (open ? 'Hide' : 'Show') + ' section navigation';
    toggle.setAttribute('aria-label', name);
    toggle.title = name;
    nav.hidden = !open;
    rail.classList.toggle('expanded', open);
    if (open) reveal(active?.button || page);
  }
  function resetLayout() { expand(!mobile.matches && desktopOpen); }
  mobile.addEventListener('change', resetLayout);
  resetLayout();
  toggle.addEventListener('click', () => {
    expand(nav.hidden);
    if (!mobile.matches) {
      desktopOpen = !nav.hidden;
      try { localStorage.setItem('marin-outline', desktopOpen ? 'open' : 'closed'); } catch {}
    }
  });
  function dismiss() { if (mobile.matches && !nav.hidden) expand(false); }
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && mobile.matches && !nav.hidden) {
      dismiss();
      toggle.focus({preventScroll:true});
    }
  });
  for (const event of ['pointerdown','focusin']) document.addEventListener(event, e => {
    if (!rail.contains(e.target)) dismiss();
  });

  // Scroll only the outline pane when a new heading becomes active.
  function reveal(button) {
    if (!button || nav.hidden) return;
    const box = button.getBoundingClientRect(), frame = nav.getBoundingClientRect();
    if (box.top < frame.top) nav.scrollTop += box.top - frame.top;
    else if (box.bottom > frame.bottom) nav.scrollTop += box.bottom - frame.bottom;
  }
  function select(entry) {
    if (entry === active) return;
    active?.button.removeAttribute('aria-current');
    active = entry;
    active?.button.setAttribute('aria-current','location');
    caption.textContent = entry?.button.textContent || page.textContent;
    reveal(entry?.button || page);
  }
  function track() {
    pending = false;
    if (!entries.length || (jumpY !== undefined && Math.abs(window.scrollY-jumpY)<1)) return;
    jumpY = undefined;
    const line = (mobile.matches ? toggle.offsetHeight : 0) + 32;
    const bottom = window.scrollY > 0 && window.scrollY+window.innerHeight >= document.documentElement.scrollHeight-2;
    let current = sectionLinks[0];
    for (const entry of entries) {
      if (!entry.target.getClientRects().length) continue;
      const y = entry.target.getBoundingClientRect().top;
      if (y <= line || (bottom && y < window.innerHeight)) current = entry;
    }
    select(current);
  }
  function schedule() {
    if (!pending) { pending = true; requestAnimationFrame(track); }
  }
  window.addEventListener('scroll',schedule,{passive:true});
  window.addEventListener('resize',schedule);
  if (window.ResizeObserver) new ResizeObserver(schedule).observe(document.getElementById('section-body'));
  function jump(entry) {
    dismiss();
    const el = entry.target;
    if (el.matches('summary')) el.parentElement.open = true;
    if (!el.matches('summary,[tabindex]')) el.tabIndex = -1;
    el.focus({preventScroll:true});
    el.scrollIntoView({block:'start',inline:'nearest'});
    jumpY = window.scrollY; // A short final section may not reach the top.
    select(entry);
  }
  function jumpTo(id) {
    const entry = sectionLinks.find(({target}) => target.id === id);
    if (entry) jump(entry);
  }

  // Include meaningful destinations on data-heavy pages without listing every row.
  const landmarks = {
    '.plan-summary':'Policy overview', '.plan-matrix-wrap':'Coverage matrix',
    '.at-scroll':'Annotation coverage', '.at-info':'Species and providers',
    '.at-policy > summary':'ID & OD selections',
    '#filters':'Filters', '#coverage-view':'Coverage matrix',
    '#table-tools':'Matching records', '#split-filters':'Filters',
    '.split-pagination':'Matching checks', '.split-summary-wrap':'Partition construction',
    '.catalogue-table-wrap':'Catalogue'
  };
  const selector = [...Object.keys(landmarks), '[data-outline]', 'h2','h3','h4',
    'figcaption > strong',
    '.policy-selection-details > summary', '.at-scope > summary', '.at-info > details > summary',
    '.coverage-notes > details > summary', '.split-methods > summary',
    '.project-policy > summary', '.project-reviews > summary',
    '.record-detail > details > summary', '.split-audit-detail > details > summary'
  ].join(',');
  function outline() {
    const list = document.createElement('ul');
    list.className = 'outline-items';
    entries = [];
    active = undefined;
    jumpY = undefined;
    caption.textContent = page.textContent;
    let group, catalogue;
    // Keep the Architecture outline at section level, including the full code example.
    const model = root.querySelector('.arch-model');
    const trainingPlan = root.querySelector('.training-plan');
    const headings = model ? model.querySelectorAll(':scope > h3') :
      trainingPlan ? trainingPlan.querySelectorAll(':scope > h2') : root.querySelectorAll(selector);
    for (const target of headings) {
      if (target.closest('[hidden],dialog,[data-outline-hidden]') || !target.getClientRects().length ||
          target.matches('.at-title h2,.at-info h3,.at-info summary')) continue;
      const rule = Object.keys(landmarks).find(key=>target.matches(key));
      let label = target.dataset.outline || landmarks[rule];
      if (!label) {
        const title = target.cloneNode(true);
        title.querySelectorAll('small,.citation,.tags').forEach(el=>el.remove());
        label = title.textContent.trim();
      }
      if (!label || label === page.textContent) continue;
      const nested = target.matches('h4,[data-outline],.at-info summary,.record-detail > details > summary');
      const li = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      const entry = {button,target};
      entries.push(entry);
      button.addEventListener('click',()=>jump(entry));
      li.append(button);
      if (target.matches('.catalogue-table-wrap')) catalogue = li;
      if (target.hasAttribute('data-outline')) group = catalogue;
      if (nested && group) {
        let sub = group.querySelector('ul');
        if (!sub) { sub = document.createElement('ul'); group.append(sub); }
        sub.append(li);
      } else {
        list.append(li);
        group = li;
      }
    }
    nav.querySelector('.outline-items')?.remove();
    if (entries.length) page.after(list);
    reveal(page);
    schedule();
  }
  const observer = new MutationObserver(outline);
  function render(pages,current,label,content) {
    observer.disconnect();
    sectionLinks = [];
    rail.hidden = !pages.length;
    if(rail.hidden){
      entries = [];
      active = page = undefined;
      nav.replaceChildren();
      return;
    }
    root = content;
    nav.setAttribute('aria-label', label);
    const list = document.createElement('ul');
    for (const item of pages) {
      const li = document.createElement('li');
      const link = document.createElement('a');
      link.href = item.href;
      link.textContent = item.name;
      const target = item.target && content.querySelector('#'+item.target);
      if (target) {
        link.dataset.sectionTarget = item.target;
        sectionLinks.push({button:link,target});
      }
      if (item.id === current) {
        if (!target) link.setAttribute('aria-current','page');
        page = link;
      }
      li.append(link);
      list.append(li);
    }
    nav.replaceChildren(list);
    dismiss();
    if (sectionLinks.length) {
      entries = sectionLinks;
      active = undefined;
      jumpY = undefined;
      select(sectionLinks.find(({button}) => button === page) || sectionLinks[0]);
      schedule();
      return;
    }
    outline();
    // These controls can redraw contents without a route change.
    if (root.querySelector('.plan')) observer.observe(root,{childList:true});
    for (const node of root.querySelectorAll('.at-info,#results')) observer.observe(node,{childList:true});
  }
  return {render,dismiss,jumpTo};
}
