/* Nearby healthcare lookup page. Text comes from the language pack. Location is requested once, on a
   button press (no watchPosition), kept only in memory for this page view, and never persisted. */
(function () {
  var root = document.querySelector('[data-facility-finder]');
  if (!root) return;

  var I18N = {};
  try { I18N = JSON.parse(document.getElementById('i18n-data').textContent); } catch (e) {}
  function T(key, vars) {
    var s = I18N[key] || key;
    if (vars) Object.keys(vars).forEach(function (k) { s = s.split('{' + k + '}').join(vars[k]); });
    return s;
  }

  var api = root.dataset.api;
  var kind = root.dataset.defaultType || 'hospital';
  var last = null; // {lat,lng} or {area}; memory only
  var status = root.querySelector('[data-status]');
  var list = root.querySelector('[data-list]');
  var fallback = root.querySelector('[data-fallback]');
  var kindButtons = root.querySelectorAll('.kind-btn');

  function paintKinds() {
    kindButtons.forEach(function (b) {
      var on = b.dataset.kind === kind;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.className = 'kind-btn rounded-full border border-sea px-4 py-2 font-bold ' +
        (on ? 'bg-sea text-white' : 'bg-white text-sea hover:bg-sea-tint');
    });
  }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text) n.textContent = text;
    return n;
  }

  function render(results) {
    list.innerHTML = '';
    if (!results.length) { status.textContent = T('fin.none'); return; }
    status.textContent = T('fin.found', { n: results.length });
    results.forEach(function (r) {
      var li = el('li', 'py-3');
      li.appendChild(el('p', 'font-bold', r.name));
      if (r.address) li.appendChild(el('p', 'text-[15px] text-ink/80', r.address));
      var meta = [];
      if (r.distance_km !== null && r.distance_km !== undefined) meta.push(T('fin.away', { d: r.distance_km }));
      if (r.open_now === true) meta.push(T('fin.open'));
      if (r.open_now === false) meta.push(T('fin.closed'));
      if (r.rating) meta.push(T('fin.rated', { r: r.rating }));
      if (meta.length) li.appendChild(el('p', 'text-sm text-ink/70', meta.join('  |  ')));
      var row = el('p', 'mt-1 flex flex-wrap gap-x-4 text-[15px]');
      if (r.phone) { var t = el('a', 'font-bold text-sea underline', T('fin.call', { p: r.phone })); t.href = 'tel:' + r.phone.replace(/[^+\d]/g, ''); row.appendChild(t); }
      if (r.maps_url) { var m = el('a', 'font-bold text-sea underline', T('fin.maps')); m.href = r.maps_url; m.target = '_blank'; m.rel = 'noopener'; row.appendChild(m); }
      li.appendChild(row);
      list.appendChild(li);
    });
  }

  function search() {
    if (!last) return;
    list.innerHTML = ''; fallback.innerHTML = '';
    status.textContent = T('fin.searching');
    var p = new URLSearchParams({ type: kind });
    if (last.area) p.set('area', last.area); else { p.set('lat', last.lat); p.set('lng', last.lng); }
    fetch(api + '?' + p.toString(), { headers: { Accept: 'application/json' } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (x.d.fallback_url) {
          var a = el('a', 'font-bold text-sea underline', T('fin.fallback'));
          a.href = x.d.fallback_url; a.target = '_blank'; a.rel = 'noopener';
          fallback.appendChild(a);
        }
        if (!x.ok) { status.textContent = x.d.error || T('chat.err_generic'); return; }
        render(x.d.results);
      })
      .catch(function () { status.textContent = T('fin.load_err'); });
  }

  kindButtons.forEach(function (b) {
    b.addEventListener('click', function () { kind = b.dataset.kind; paintKinds(); search(); });
  });

  root.querySelector('[data-use-location]').addEventListener('click', function () {
    if (!navigator.geolocation) { status.textContent = T('fin.no_geo'); return; }
    status.textContent = T('fin.wait_perm');
    navigator.geolocation.getCurrentPosition(function (pos) {
      last = { lat: pos.coords.latitude, lng: pos.coords.longitude };
      search();
    }, function () {
      status.textContent = T('fin.geo_denied');
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 });
  });

  root.querySelector('[data-area-form]').addEventListener('submit', function (e) {
    e.preventDefault();
    var v = new FormData(e.target).get('area').trim();
    if (!v) { status.textContent = T('fin.type_area'); return; }
    last = { area: v };
    search();
  });

  paintKinds();
})();
