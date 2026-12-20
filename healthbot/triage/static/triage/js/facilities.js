/* Find care nearby: search + interactive map (Leaflet / OpenStreetMap tiles). All text comes from the language
   pack. Location is requested once, on a button press (no watchPosition), kept only in memory for this page
   view, and never stored. */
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
  var KINDS = ['hospital', 'clinic', 'pharmacy'];
  var fromUrl = new URLSearchParams(window.location.search).get('type');
  var kind = KINDS.indexOf(fromUrl) >= 0 ? fromUrl : (root.dataset.defaultType || 'hospital');
  var radius = 5;
  var last = null;                         // {lat,lng} or {area}; memory only
  var status = root.querySelector('[data-status]');
  var list = root.querySelector('[data-list]');
  var fallback = root.querySelector('[data-fallback]');
  var mapEl = root.querySelector('[data-map]');
  var mapOff = root.querySelector('[data-map-off]');
  var radiusSel = root.querySelector('[data-radius]');
  var kindButtons = root.querySelectorAll('.kind-btn');

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null && text !== '') n.textContent = text;
    return n;
  }

  /* ---- controls ---- */
  [2, 5, 10, 20].forEach(function (km) {
    var o = el('option', '', T('fin.km_n', { n: km }));
    o.value = km; if (km === radius) o.selected = true;
    radiusSel.appendChild(o);
  });
  radiusSel.addEventListener('change', function () { radius = parseFloat(radiusSel.value) || 5; search(); });

  function paintKinds() {
    kindButtons.forEach(function (b) {
      var on = b.dataset.kind === kind;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.className = 'kind-btn rounded-full border border-sea px-4 py-2 font-bold ' +
        (on ? 'bg-sea text-white' : 'bg-white text-sea hover:bg-sea-tint');
    });
  }

  /* ---- map ---- */
  var map = null, layer = null, pins = [], items = [], active = -1;
  function initMap() {
    if (!window.L) { mapEl.classList.add('hidden'); mapOff.classList.remove('hidden'); return; }
    var lkBounds = L.latLngBounds([5.85, 79.80], [9.85, 81.90]);
    map = L.map(mapEl, {
      scrollWheelZoom: false,
      maxBounds: lkBounds,
      maxBoundsViscosity: 1.0,
      minZoom: 9,
      maxZoom: 18
    }).setView([7.8731, 80.7718], 9);
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 19,
      attribution: 'Tiles &copy; Esri'
    }).addTo(map);
    layer = L.layerGroup().addTo(map);
  }
  function pinIcon(n, on) {
    return L.divIcon({ className: '', html: '<span class="hb-pin' + (on ? ' active' : '') + '">' + n + '</span>',
                       iconSize: [30, 30], iconAnchor: [15, 15], popupAnchor: [0, -14] });
  }
  function popupFor(r) {
    var d = el('div');
    d.appendChild(el('strong', '', r.name));
    if (r.address) d.appendChild(el('div', '', r.address));
    var a = el('a', '', T('fin.directions')); a.href = r.maps_url; a.target = '_blank'; a.rel = 'noopener';
    d.appendChild(a);
    return d;
  }
  function setActive(i, fly) {
    if (active >= 0 && pins[active]) { pins[active].setIcon(pinIcon(active + 1, false)); items[active].classList.remove('bg-sea-tint'); }
    active = i;
    if (i < 0) return;
    if (pins[i]) { pins[i].setIcon(pinIcon(i + 1, true)); if (fly) { map.setView(pins[i].getLatLng(), Math.max(map.getZoom(), 15)); pins[i].openPopup(); } }
    items[i].classList.add('bg-sea-tint');
  }

  /* ---- results ---- */
  function render(data) {
    var results = data.results || [];
    list.innerHTML = ''; pins = []; items = []; active = -1;
    if (layer) layer.clearLayers();
    if (!results.length) { status.textContent = T('fin.none'); return; }

    var msg = T('fin.found', { n: results.length });
    if (data.expanded) msg += ' ' + T('fin.expanded');
    status.textContent = msg + ' ' + T('fin.source', { s: data.source === 'google' ? 'Google Maps' : 'OpenStreetMap' });

    var bounds = [];
    if (map && last && last.lat !== undefined) {              // the patient's own position (only when they shared it)
      var me = L.circleMarker([last.lat, last.lng], { radius: 8, color: '#fff', weight: 3, fillColor: '#1a73e8', fillOpacity: 1 })
        .bindTooltip(T('fin.you_are_here')).addTo(layer);
      L.circle([last.lat, last.lng], { radius: radius * 1000, color: '#0b5c6b', weight: 1, fillOpacity: 0.04 }).addTo(layer);
      bounds.push(me.getLatLng());
    }

    results.forEach(function (r, i) {
      var li = el('li', 'flex gap-3 py-3 cursor-pointer px-2 rounded');
      var badge = el('span', 'mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full bg-sea text-sm font-bold text-white', String(i + 1));
      var body = el('div', 'min-w-0');
      body.appendChild(el('p', 'font-bold', r.name));
      if (r.address) body.appendChild(el('p', 'text-[15px] text-ink/80', r.address));
      var meta = [];
      if (r.distance_km !== null && r.distance_km !== undefined) meta.push(T('fin.away', { d: r.distance_km }));
      if (r.open_now === true) meta.push(T('fin.open'));
      if (r.open_now === false) meta.push(T('fin.closed'));
      if (r.hours) meta.push(T('fin.hours', { h: r.hours }));
      if (r.rating) meta.push(T('fin.rated', { r: r.rating }));
      if (meta.length) body.appendChild(el('p', 'text-sm text-ink/70', meta.join('  |  ')));
      var row = el('p', 'mt-1 flex flex-wrap gap-x-4 text-[15px]');
      var dir = el('a', 'font-bold text-sea underline', T('fin.directions')); dir.href = r.maps_url; dir.target = '_blank'; dir.rel = 'noopener';
      row.appendChild(dir);

      var query = [r.name, r.address, 'Sri Lanka'].filter(Boolean).join(' ');
      var info = el('a', 'font-bold text-sea underline', 'More info');
      info.href = 'https://www.google.com/search?q=' + encodeURIComponent(query);
      info.target = '_blank';
      info.rel = 'noopener';
      row.appendChild(info);

      if (r.phone) { var t = el('a', 'font-bold text-sea underline', T('fin.call', { p: r.phone })); t.href = 'tel:' + r.phone.replace(/[^+\d]/g, ''); row.appendChild(t); }
      body.appendChild(row);
      li.appendChild(badge); li.appendChild(body);
      list.appendChild(li); items.push(li);
      li.addEventListener('click', function (e) { if (e.target.tagName !== 'A') setActive(i, true); });

      if (map && r.lat !== undefined) {
        var m = L.marker([r.lat, r.lng], { icon: pinIcon(i + 1, false), title: r.name, keyboard: true }).addTo(layer);
        m.bindPopup(popupFor(r));
        m.on('click', function () { setActive(i, false); items[i].scrollIntoView({ block: 'nearest', behavior: 'smooth' }); });
        pins.push(m); bounds.push(m.getLatLng());
      } else { pins.push(null); }
    });

    if (map && bounds.length) {
      if (bounds.length === 1) map.setView(bounds[0], 15);
      else map.fitBounds(L.latLngBounds(bounds).pad(0.15), { maxZoom: 16 });
    }
  }

  var activeController = null;
  function search() {
    if (!last) return;
    if (activeController) { try { activeController.abort(); } catch (e) {} }
    activeController = window.AbortController ? new AbortController() : null;

    list.innerHTML = ''; fallback.innerHTML = '';
    status.textContent = T('fin.searching');
    var p = new URLSearchParams({ type: kind, radius: radius });
    if (last.area) p.set('area', last.area); else { p.set('lat', last.lat); p.set('lng', last.lng); }
    fetch(api + '?' + p.toString(), {
      headers: { Accept: 'application/json' },
      signal: activeController ? activeController.signal : undefined
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (x.d.fallback_url) {
          var a = el('a', 'font-bold text-sea underline', T('fin.fallback'));
          a.href = x.d.fallback_url; a.target = '_blank'; a.rel = 'noopener';
          fallback.appendChild(a);
        }
        if (!x.ok) { status.textContent = x.d.error || T('chat.err_generic'); return; }
        render(x.d);
      })
      .catch(function (err) {
        if (err && err.name === 'AbortError') return;
        status.textContent = T('fin.load_err');
      });
  }

  kindButtons.forEach(function (b) {
    b.addEventListener('click', function () { kind = b.dataset.kind; paintKinds(); search(); });
  });

  root.querySelector('[data-use-location]').addEventListener('click', function () {
    if (!navigator.geolocation) { status.textContent = T('fin.no_geo'); return; }
    status.textContent = T('fin.wait_perm');

    var areaInput = root.querySelector('[data-area-form] input[name="area"]');
    var finished = false;

    function onSuccess(pos) {
      if (finished) return;
      finished = true;
      if (areaInput) areaInput.value = '';
      last = { lat: pos.coords.latitude, lng: pos.coords.longitude };
      search();
    }

    function onFail(err, retried) {
      if (finished) return;
      // Permission denied (code 1) nam aye try karala wadak na
      if (err && err.code === 1) {
        finished = true;
        status.textContent = T('fin.geo_denied');
        return;
      }
      // Timeout / unavailable nam Wi-Fi/Network location eken retry karanawa
      if (!retried) {
        navigator.geolocation.getCurrentPosition(
          onSuccess,
          function (err2) { onFail(err2, true); },
          { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
        );
        return;
      }
      finished = true;
      status.textContent = T('fin.geo_denied');
    }

    navigator.geolocation.getCurrentPosition(
      onSuccess,
      function (err) { onFail(err, false); },
      { enableHighAccuracy: true, timeout: 5000, maximumAge: 30000 }
    );
  });

  root.querySelector('[data-area-form]').addEventListener('submit', function (e) {
    e.preventDefault();
    var v = new FormData(e.target).get('area').trim();
    if (!v) { status.textContent = T('fin.type_area'); return; }
    last = { area: v };
    search();
  });

  paintKinds();
  initMap();
})();
