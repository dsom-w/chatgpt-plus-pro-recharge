// OKAI66 v2 — only build-time metadata, never text, raw URLs, referrers or user input.
function setupOkaiTracking(onProduct) {
  if (window.cleanGuideEvent) return;
  const { repo, page, from } = document.body.dataset;
  const entries = new Map();
  for (const a of document.querySelectorAll('a[data-entry]')) {
    const { entry, position, intent, campaign, cta, to } = a.dataset;
    const kind = a.matches('.cta, [data-cta]') ? 'button' : 'link';
    const props = { repo, page, from, to, campaign, entry, position, intent, kind };
    if (cta) props.cta = cta; // 03 legacy property
    entries.set(a, props);
  }

  // Sanitize Umami's automatic page and referrer fields too. Retain known
  // public attribution values, never arbitrary query strings or ad identifiers.
  const publicTags = {
    utm_source: new Set(['github', 'google', 'bing', 'imi0801-plus-guide', 'imi0801-recharge-guide', 'dsom-pro-recharge']),
    utm_medium: new Set(['pages', 'readme', 'organic', 'referral', 'cpc', 'ppc', 'paid', 'paidsearch', 'paid_search', 'display', 'cpm']),
    utm_campaign: new Set(['home', 'readme', page]),
    utm_content: new Set(),
  };
  for (const { campaign, entry } of entries.values()) {
    publicTags.utm_campaign.add(campaign);
    publicTags.utm_content.add(entry);
    publicTags.utm_content.add('r' + repo + '_' + entry);
  }
  window.cleanGuideEvent = function (_type, payload) {
    const url = new URL(from, location.origin);
    const incoming = new URLSearchParams(location.search);
    for (const key of ['gclid', 'msclkid', 'gbraid', 'wbraid']) {
      if (incoming.has(key)) url.searchParams.set(key, 'present');
    }
    for (const [key, allowed] of Object.entries(publicTags)) {
      const value = incoming.get(key);
      if (value && allowed.has(value.toLowerCase())) url.searchParams.set(key, value);
    }
    const ref = document.referrer ? new URL(document.referrer).origin : '';
    return { ...payload, url: url.href, referrer: ref && ref !== 'null' ? ref + '/' : '' };
  };

  function send(name, props) {
    try {
      if (typeof window.umami?.track !== 'function') return false;
      Promise.resolve(window.umami.track(name, props)).catch(() => {});
      return true; // attempted; not an acknowledgement from the analytics server
    } catch { return false; }
  }

  const exposed = new Set();
  const clicked = new Set();
  const candidates = new Set();
  const timers = new Map();
  const bars = document.querySelectorAll('.site-header, .mobile-bar, #sticky');
  let observer;

  function visible(a) {
    if (document.visibilityState !== 'visible') return false;
    const r = a.getBoundingClientRect();
    if (!r.width || !r.height) return false;
    let top = 0, bottom = innerHeight;
    for (const bar of bars) {
      if (bar.contains(a)) continue;
      const b = bar.getBoundingClientRect();
      if (!b.height) continue;
      if (b.top <= 0) top = Math.max(top, b.bottom);
      if (b.bottom >= innerHeight - 1) bottom = Math.min(bottom, b.top);
    }
    const w = Math.max(0, Math.min(innerWidth, r.right) - Math.max(0, r.left));
    const h = Math.max(0, Math.min(bottom, r.bottom) - Math.max(top, r.top));
    if (w * h < r.width * r.height / 2) return false;
    const style = getComputedStyle(a);
    return style.visibility === 'visible' && style.opacity !== '0' &&
      a.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
  }

  function cancel(a) {
    clearTimeout(timers.get(a));
    timers.delete(a);
  }

  function expose(a) {
    cancel(a);
    const props = entries.get(a);
    if (!observer || exposed.has(a) || a.origin !== 'https://okai66.com' ||
        a.pathname !== props.to || !visible(a)) return;
    if (send('okai66_impression', props)) {
      exposed.add(a);
      candidates.delete(a);
      observer.unobserve(a);
    }
  }

  function activate(event) {
    if (event.button !== (event.type === 'auxclick' ? 1 : 0)) return;
    const a = event.target.closest?.('a[data-entry]');
    const props = entries.get(a);
    if (!props || a.origin !== 'https://okai66.com' || a.pathname !== props.to) return;
    // A fast, actually visible activation can qualify before the dwell timer.
    if (props.kind === 'button') expose(a);
    const ctr = props.kind === 'link' ? 'na' : !exposed.has(a) ? 'unseen' :
      clicked.has(a) ? 'repeat' : 'first';
    const activation = event.type === 'auxclick' ? 'middle' : 'primary';
    if (send('okai66_click', { ...props, ctr, activation }) && ctr === 'first') clicked.add(a);
    if (props.cta && onProduct) onProduct(a, props);
  }
  document.addEventListener('click', activate);
  document.addEventListener('auxclick', activate);

  if (typeof IntersectionObserver !== 'function') return;
  // Recheck only uncounted, intersecting buttons: fixed bars can cover a link
  // without changing its viewport intersection. Stop observing after one hit.
  function refresh() {
    for (const a of candidates) {
      if (typeof window.umami?.track !== 'function' || !visible(a)) cancel(a);
      else if (!timers.has(a)) timers.set(a, setTimeout(() => expose(a), 500));
    }
  }
  observer = new IntersectionObserver(records => {
    for (const { target: a, isIntersecting, intersectionRatio } of records) {
      if (!exposed.has(a) && isIntersecting && intersectionRatio >= 0.5) candidates.add(a);
      else { candidates.delete(a); cancel(a); }
    }
    refresh();
  }, { threshold: 0.5 });
  for (const [a, props] of entries) if (props.kind === 'button') observer.observe(a);
  let frame;
  function schedule() {
    if (!frame && candidates.size && window.umami) frame = requestAnimationFrame(() => { frame = 0; refresh(); });
  }
  document.addEventListener('DOMContentLoaded', refresh, { once: true });
  document.addEventListener('visibilitychange', refresh);
  document.querySelector('.sticky-x')?.addEventListener('click', schedule);
  window.addEventListener('scroll', schedule, { passive: true });
  window.addEventListener('resize', schedule);
  window.addEventListener('load', refresh, { once: true });
}

setupOkaiTracking();
