/* Chat UI. All visible text comes from the language pack (window I18N). The conversation lives in this
   browser tab only (sessionStorage); nothing is sent to the server except the message being analysed.
   Location is requested once, on a button press, and never persisted. */
(function () {
  var root = document.getElementById('chat');
  if (!root) return;

  var I18N = {};
  try { I18N = JSON.parse(document.getElementById('i18n-data').textContent); } catch (e) {}
  function T(key, vars) {
    var s = I18N[key] || key;
    if (vars) Object.keys(vars).forEach(function (k) { s = s.split('{' + k + '}').join(vars[k]); });
    return s;
  }

  var api = root.dataset.api, facApi = root.dataset.facApi, csrf = root.dataset.csrf, LANG = root.dataset.lang || 'en';
  var log = root.querySelector('[data-log]');
  var chips = root.querySelector('[data-chips]');
  var form = root.querySelector('[data-form]');
  var input = form.querySelector('input');
  var sendBtn = form.querySelector('button');
  var agreed = false, busy = false, replaying = false;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var TONE = { low: 'bg-low text-white', moderate: 'bg-mod text-white', high: 'bg-high text-white' };
  var KINDS = ['hospital', 'clinic', 'pharmacy'];

  /* ---- history kept in this tab (survives moving between pages, cleared on tab close or "Clear chat") ---- */
  // Entries are stored language-neutral: bot lines as string KEYS, answers as the user's original message.
  // When the language changes, the chat is rebuilt in the new language (answers are re-requested), so the
  // conversation is kept and only its language changes.
  var KEY = 'hb_chat_v3', history = [];
  function save() { try { sessionStorage.setItem(KEY, JSON.stringify({ agreed: agreed, history: history })); } catch (e) {} }
  function load() {
    try {
      var d = JSON.parse(sessionStorage.getItem(KEY) || 'null');
      if (d && Array.isArray(d.history)) return d;
    } catch (e) {}
    return null;
  }
  function rec(entry) { if (replaying) return; history.push(entry); save(); }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function scrollDown() {
    window.scrollTo({ top: document.body.scrollHeight, behavior: (reduce || replaying) ? 'auto' : 'smooth' });
  }
  function pause(ms) { return new Promise(function (r) { setTimeout(r, reduce ? 0 : ms); }); }

  /* ---- bubbles ---- */
  function botBubble() {
    var row = el('div', 'flex items-end gap-2');
    var av = el('span', 'grid h-8 w-8 shrink-0 place-items-center rounded-full bg-sea text-white text-xs font-bold', 'AI');
    av.setAttribute('aria-hidden', 'true');
    var b = el('div', 'max-w-[88%] space-y-3 rounded-2xl rounded-bl-sm bg-mist px-4 py-3');
    row.appendChild(av); row.appendChild(b); log.appendChild(row); scrollDown();
    return b;
  }
  function botText(text) {              // not saved (errors, location prompts)
    var b = botBubble(); b.appendChild(el('p', 'text-[17px] leading-relaxed', text));
    return b;
  }
  function botKey(key) {                 // saved by key, so it is re-rendered in whatever language is active
    var b = botText(T(key)); rec({ t: 'bot', key: key }); return b;
  }
  function userBubble(text) {
    var row = el('div', 'flex justify-end');
    row.appendChild(el('p', 'max-w-[85%] rounded-2xl rounded-br-sm bg-sea px-4 py-3 text-[17px] leading-relaxed text-white', text));
    log.appendChild(row); scrollDown();
  }
  function userText(text) { userBubble(text); rec({ t: 'user', text: text }); }          // what the user typed, as typed
  function userKey(key) { userBubble(T(key)); rec({ t: 'user_key', key: key }); }        // fixed button text, translatable
  function typing() {
    var row = el('div', 'flex items-end gap-2');
    row.appendChild(el('span', 'grid h-8 w-8 shrink-0 place-items-center rounded-full bg-sea text-white text-xs font-bold', 'AI'));
    var b = el('div', 'rounded-2xl rounded-bl-sm bg-mist px-4 py-3 text-ink/70', T('chat.typing'));
    b.setAttribute('role', 'status');
    row.appendChild(b); log.appendChild(row); scrollDown();
    return function () { row.remove(); };
  }
  function button(label, cls, onClick) {
    var b = el('button', cls, label); b.type = 'button'; b.addEventListener('click', onClick); return b;
  }
  var OUTLINE = 'rounded-full border border-sea bg-white px-4 py-2 font-bold text-sea hover:bg-sea-tint';
  var SOLID = 'rounded-full bg-sea px-5 py-2 font-bold text-white hover:bg-sea-dark';

  /* ---- start: greeting + consent ---- */
  function consentBubble(active) {
    var b = botBubble();
    var p = el('p', 'text-[15px] leading-relaxed');
    p.appendChild(el('strong', '', T('consent.before') + ' '));
    p.appendChild(document.createTextNode(T('consent.body')));
    b.appendChild(p);
    if (active) {
      b.appendChild(button(T('consent.button'), SOLID, function (e) {
        e.currentTarget.disabled = true;
        agreed = true;
        userKey('consent.button');
        enableInput(true);
        botKey('chat.great');
      }));
    }
    return b;
  }

  function start() {
    botKey('chat.greeting');
    consentBubble(true);
    rec({ t: 'consent' });
  }

  function enableInput(focus) {
    input.disabled = false; sendBtn.disabled = false;
    if (focus) input.focus();
    chips.innerHTML = '';
    for (var i = 1; i <= 6; i++) {
      (function (ex) {
        chips.appendChild(button(ex, 'rounded-full border border-sea/40 bg-white px-3 py-1 text-sm hover:bg-sea-tint', function () { send(ex); }));
      })(T('ex.' + i));
    }
  }

  /* ---- sending ---- */
  function send(text) {
    text = (text || '').trim();
    if (!text || busy || !agreed) return;
    busy = true; input.value = ''; input.disabled = true; sendBtn.disabled = true;
    userText(text);
    var done = typing();
    var req = fetch(api, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf, Accept: 'application/json' },
      body: JSON.stringify({ message: text, agree: true })
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
    Promise.all([req, pause(700)]).then(function (res) {
      done();
      if (!res[0].ok) { botText(res[0].d.error || T('chat.err_generic')); }
      else { renderResult(res[0].d, text); }
    }).catch(function () {
      done(); botText(T('chat.err_server'));
    }).then(function () {
      busy = false; input.disabled = false; sendBtn.disabled = false; input.focus();
    });
  }

  /* ---- bot answer ---- */
  function section(title, text) {
    var d = el('div');
    d.appendChild(el('p', 'font-bold', title));
    d.appendChild(el('p', 'text-[16px] leading-relaxed', text));
    return d;
  }

  function renderResult(p, msg) {
    rec({ t: 'result', msg: msg, lang: LANG, p: p });
    var b = botBubble();

    // 1. How urgent is it? Each instruction appears once: HIGH = the call button, MODERATE = the time frame.
    var band = el('div', 'rounded-xl px-4 py-4 ' + (TONE[p.tone] || TONE.moderate));
    band.appendChild(el('p', 'font-bold opacity-95', p.label));
    band.appendChild(el('p', 'mt-1 text-2xl font-bold leading-tight', p.headline));
    band.appendChild(el('p', 'mt-2 text-[16px] leading-relaxed', p.meaning));
    if (p.urgency === 'MODERATE') band.appendChild(el('p', 'mt-2 text-[16px] font-bold', p.action));
    if (p.urgency === 'HIGH') {
      var call = el('a', 'mt-3 inline-block rounded-md bg-white px-5 py-3 text-lg font-bold text-high', T('chat.call_now'));
      call.href = 'tel:1990';
      band.appendChild(call);
    }
    b.appendChild(band);

    // 2. What is going on, what to do, when to get help (HIGH: the band and the steps already say "get help now")
    if (p.low_confidence) {
      b.appendChild(el('p', 'text-[16px] leading-relaxed', T('chat.low_conf')));
    } else if (!p.top && p.red_flags.length) {      // emergency rule without a linked topic: show its own message
      p.red_flags.forEach(function (f) { b.appendChild(el('p', 'text-[16px] leading-relaxed', f.message)); });
    } else if (p.top) {
      var t = p.top;
      b.appendChild(section(T('chat.about') + ' ' + t.title, t.summary));
      b.appendChild(section(T('chat.do_now'), t.guidance));
      if (p.urgency !== 'HIGH') b.appendChild(section(T('chat.get_help'), t.seek_care));
      if (t.english_only) b.appendChild(el('p', 'text-sm text-ink/70', T('chat.english_only')));
    }

    // Technical details are only sent to logged-in staff (testing and the project report). English on purpose.
    if (p.debug) {
      var d2 = el('details', 'rounded-lg border border-dashed border-ink/30 bg-white p-3');
      d2.appendChild(el('summary', 'cursor-pointer font-bold', 'Staff only: how this was decided'));
      d2.appendChild(el('p', 'mt-2 text-[15px]', 'Cleaned text: ' + (p.debug.normalised || '(nothing left)')));
      p.debug.applied.forEach(function (a) { d2.appendChild(el('p', 'text-[15px]', a.source + ' -> ' + a.english + ' (' + a.kind + ')')); });
      p.debug.reasons.forEach(function (r) { d2.appendChild(el('p', 'mt-1 text-[15px]', r)); });
      p.debug.matches.forEach(function (m) {
        d2.appendChild(el('p', 'mt-1 text-[15px]', m.pct + '%  ' + m.title + '  [' + m.terms.join(', ') + ']'));
      });
      b.appendChild(d2);
    }

    // 3. Next steps
    var next = el('div', 'flex flex-wrap gap-2 pt-1');
    var label = p.default_facility === 'pharmacy' ? T('chat.find_pharmacies') : T('chat.find_hospitals');
    next.appendChild(button(label, SOLID, function () { facilityBubble(p.default_facility); }));
    next.appendChild(button(T('chat.other_symptoms'), OUTLINE, function () {
      botKey('chat.other_prompt'); input.focus();
    }));
    b.appendChild(next);
  }

  /* ---- nearby care inside the chat (not saved to history) ---- */
  function facilityBubble(defaultKind) {
    var kind = defaultKind || 'hospital', last = null;
    var b = botText(T('chat.where'), false);
    var kinds = el('div', 'flex flex-wrap gap-2');
    var status = el('p', 'text-[15px]'); status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
    var list = el('ul', 'divide-y divide-ink/10');
    var fb = el('p', 'text-[15px]');

    function paint() {
      kinds.innerHTML = '';
      KINDS.forEach(function (k) {
        var on = k === kind;
        var btn = button(T('kind.' + k), 'rounded-full border border-sea px-4 py-2 font-bold ' + (on ? 'bg-sea text-white' : 'bg-white text-sea hover:bg-sea-tint'),
          function () { kind = k; paint(); search(); });
        btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        kinds.appendChild(btn);
      });
    }
    function render(results) {
      list.innerHTML = '';
      if (!results.length) { status.textContent = T('fin.none'); return; }
      status.textContent = T('chat.here', { n: results.length });
      results.forEach(function (r) {
        var li = el('li', 'py-2');
        li.appendChild(el('p', 'font-bold', r.name));
        if (r.address) li.appendChild(el('p', 'text-[15px] text-ink/80', r.address));
        var meta = [];
        if (r.distance_km !== null && r.distance_km !== undefined) meta.push(T('fin.away', { d: r.distance_km }));
        if (r.open_now === true) meta.push(T('fin.open'));
        if (r.open_now === false) meta.push(T('fin.closed'));
        if (meta.length) li.appendChild(el('p', 'text-sm text-ink/70', meta.join(' | ')));
        var row = el('p', 'mt-1 flex flex-wrap gap-x-4 text-[15px]');
        if (r.phone) { var c = el('a', 'font-bold text-sea underline', T('fin.call', { p: r.phone })); c.href = 'tel:' + r.phone.replace(/[^+\d]/g, ''); row.appendChild(c); }
        if (r.maps_url) { var m = el('a', 'font-bold text-sea underline', T('fin.maps')); m.href = r.maps_url; m.target = '_blank'; m.rel = 'noopener'; row.appendChild(m); }
        li.appendChild(row); list.appendChild(li);
      });
      scrollDown();
    }
    function search() {
      if (!last) return;
      list.innerHTML = ''; fb.innerHTML = ''; status.textContent = T('fin.searching');
      var q = new URLSearchParams({ type: kind });
      if (last.area) q.set('area', last.area); else { q.set('lat', last.lat); q.set('lng', last.lng); }
      fetch(facApi + '?' + q.toString(), { headers: { Accept: 'application/json' } })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (x) {
          if (x.d.fallback_url) {
            var a = el('a', 'font-bold text-sea underline', T('fin.fallback'));
            a.href = x.d.fallback_url; a.target = '_blank'; a.rel = 'noopener'; fb.appendChild(a);
          }
          if (!x.ok) { status.textContent = x.d.error || T('chat.err_generic'); return; }
          render(x.d.results);
        })
        .catch(function () { status.textContent = T('fin.load_err'); });
    }

    var loc = button(T('fin.use_location'), SOLID, function () {
      if (!navigator.geolocation) { status.textContent = T('fin.no_geo'); return; }
      status.textContent = T('fin.wait_perm');
      navigator.geolocation.getCurrentPosition(function (pos) {
        last = { lat: pos.coords.latitude, lng: pos.coords.longitude }; search();
      }, function () {
        status.textContent = T('fin.geo_denied');
      }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 });
    });
    var af = el('form', 'flex gap-2');
    var ai = el('input', 'min-w-0 flex-1 rounded-full border border-ink/30 bg-white px-4 py-2');
    ai.placeholder = T('fin.area_placeholder'); ai.maxLength = 100; ai.setAttribute('aria-label', T('fin.area_label'));
    af.appendChild(ai); af.appendChild(el('button', OUTLINE, T('fin.search')));
    af.addEventListener('submit', function (e) {
      e.preventDefault();
      var v = ai.value.trim();
      if (!v) { status.textContent = T('fin.type_area'); return; }
      last = { area: v }; search();
    });

    b.appendChild(kinds); b.appendChild(loc); b.appendChild(af);
    b.appendChild(status); b.appendChild(list); b.appendChild(fb);
    paint();
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); send(input.value); });

  function reset() {
    try { sessionStorage.removeItem(KEY); } catch (e) {}
    history = []; agreed = false; busy = false;
    log.innerHTML = ''; chips.innerHTML = ''; input.value = '';
    input.disabled = true; sendBtn.disabled = true;
    start();
  }
  var clearBtn = root.querySelector('[data-clear]');
  if (clearBtn) clearBtn.addEventListener('click', reset);

  function ask(message) {
    return fetch(api, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf, Accept: 'application/json' },
      body: JSON.stringify({ message: message, agree: true })
    }).then(function (r) { return r.ok ? r.json() : null; });
  }
  function refresh(e) {      // answer stored in another language -> ask again in the current one
    if (e.t !== 'result' || e.lang === LANG || !e.msg) return Promise.resolve();
    return ask(e.msg).then(function (d) { if (d) { e.p = d; e.lang = LANG; } }).catch(function () {});
  }
  function replay(entries) {
    replaying = true;
    entries.forEach(function (e) {
      if (e.t === 'bot') botText(T(e.key));
      else if (e.t === 'user') userBubble(e.text);
      else if (e.t === 'user_key') userBubble(T(e.key));
      else if (e.t === 'consent') consentBubble(!agreed);
      else if (e.t === 'result') renderResult(e.p, e.msg);
    });
    replaying = false;
    if (agreed) enableInput(false);
  }

  var saved = load();
  if (saved && saved.history.length) {
    agreed = !!saved.agreed;
    history = saved.history.filter(function (e) { return e.t !== 'bot' || e.key; });   // drop old text-only lines
    Promise.all(history.map(refresh)).then(function () { replay(history); save(); });
  } else {
    start();
  }
})();
