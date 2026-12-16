/* ============================================================
   JAZZ CIRCUIT RIDERS — main.js
   Three jobs: light the circuit, play the music, list the shows.
   No dependencies, no build step.
   ============================================================ */

(function () {
  'use strict';

  // No %c styling here - consoles that don't support it print the raw CSS,
  // which looks like a bug rather than a signature.
  console.log(
    'Jazz Circuit Riders\n' +
    'Standards for rooms that listen. Chelsea, Michigan.\n' +
    'No framework, no tracker, no build step.\n' +
    'Listen to all five and the set has an encore.'
  );

  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- year in the footer ---------- */
  var yearEl = document.getElementById('year');
  if (yearEl) yearEl.textContent = new Date().getFullYear();

  /* ============================================================
     1. THE CIRCUIT LIGHTS UP AS YOU SCROLL
     ============================================================ */
  var nodes = document.querySelectorAll('[data-node]');

  if (reduceMotion || !('IntersectionObserver' in window)) {
    nodes.forEach(function (n) { n.classList.add('lit'); });
  } else {
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('lit');
          obs.unobserve(entry.target);
        }
      });
    }, { rootMargin: '0px 0px -18% 0px', threshold: 0.1 });

    nodes.forEach(function (n) { obs.observe(n); });
  }

  /* ============================================================
     2. AUDIO PLAYERS
     Each track checks whether its file actually exists and removes itself
     if it doesn't. Upload one song and one player appears. Upload three and
     three appear. Nothing to edit in between.
     ============================================================ */
  var tracks = Array.prototype.slice.call(document.querySelectorAll('.track'));
  var current = null;
  var finished = [];   // tracks played all the way through

  function fmt(seconds) {
    if (!isFinite(seconds) || seconds < 0) seconds = 0;
    var m = Math.floor(seconds / 60);
    var s = Math.floor(seconds % 60);
    return m + ':' + (s < 10 ? '0' : '') + s;
  }

  tracks.forEach(function (track) {
    var btn = track.querySelector('.track-btn');
    var bar = track.querySelector('.track-bar');
    var time = track.querySelector('.track-time');
    var src = track.getAttribute('data-src');
    var titleEl = track.querySelector('.track-title');
    var label = titleEl ? titleEl.textContent.trim() : 'track';
    var seeking = false;
    var audio = null;

    // Nothing is fetched until a play button is pressed. Creating Audio
    // objects on load pulled 22MB of MP3 before anyone asked to hear a note,
    // which starved the hero image and put Largest Contentful Paint at 52s.
    function build() {
      if (audio) return audio;
      audio = new Audio(src);
      audio.preload = 'auto';

      audio.addEventListener('loadedmetadata', function () {
        time.textContent = fmt(audio.duration);
      });

      audio.addEventListener('timeupdate', function () {
        if (!audio.duration || seeking) return;
        var pct = audio.currentTime / audio.duration * 100;
        bar.value = pct;
        bar.style.setProperty('--pct', pct + '%');
        time.textContent = fmt(audio.duration - audio.currentTime);
      });

      audio.addEventListener('ended', function () {
        // Heard the whole thing? Note it. Five of five earns the encore.
        if (finished.indexOf(src) === -1) finished.push(src);
        if (finished.length === tracks.length) {
          var enc = document.getElementById('encore');
          if (enc) enc.hidden = false;
        }
        track.classList.remove('playing');
        bar.value = 0;
        bar.style.setProperty('--pct', '0%');
        btn.setAttribute('aria-label', 'Play ' + label);
        audio.currentTime = 0;
        current = null;
      });

      audio.addEventListener('error', function () {
        track.classList.remove('playing');
        time.textContent = '\u2014';
        btn.disabled = true;
        btn.setAttribute('aria-label', label + ' is unavailable');
      });

      return audio;
    }

    btn.addEventListener('click', function () {
      var a = build();

      if (current && current !== a) {
        current.pause();
        tracks.forEach(function (t) { t.classList.remove('playing'); });
      }

      if (a.paused) {
        a.play().then(function () {
          track.classList.add('playing');
          btn.setAttribute('aria-label', 'Pause ' + label);
          current = a;
        }).catch(function () {
          track.classList.remove('playing');
        });
      } else {
        a.pause();
        track.classList.remove('playing');
        btn.setAttribute('aria-label', 'Play ' + label);
        current = null;
      }
    });

    bar.addEventListener('input', function () {
      seeking = true;
      bar.style.setProperty('--pct', bar.value + '%');
    });
    bar.addEventListener('change', function () {
      seeking = false;
      if (audio && audio.duration) audio.currentTime = (bar.value / 100) * audio.duration;
    });
  });

  /* ============================================================
     3. SHOWS — read from shows.json, hide anything in the past
     ============================================================ */
  var FALLBACK_SHOWS = [];

  var MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  var DAYS = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
  var list = document.getElementById('shows-list');
  if (!list) return;

  // Parse YYYY-MM-DD as a LOCAL date. Using new Date(str) treats it as
  // UTC and shifts the date backwards a day in the Americas.
  function parseLocal(str) {
    var p = String(str).split('-');
    return new Date(+p[0], (+p[1]) - 1, +p[2]);
  }

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  // Every URL that comes from shows.json goes through here before it becomes
  // an href or src. Escaping stops it breaking out of the attribute; it does
  // NOT stop "javascript:..." running when tapped. Only full https:// links and
  // plain paths inside this site survive. Anything else returns '' and the
  // row shows plain text instead of a link. test_site.py applies the same rule
  // and fails the build, so this is the second lock, not the only one.
  function safeUrl(u) {
    u = String(u == null ? '' : u).trim();
    if (/^https:\/\/[^\s"'<>]+$/i.test(u)) return u;
    if (/^[a-z0-9][\w\-.\/]*$/i.test(u) && u.indexOf('..') === -1) return u;
    if (u) console.warn('shows.json: ignored a link that is not https:// - ' + u.slice(0, 60));
    return '';
  }

  function render(shows) {
    var today = new Date();
    today.setHours(0, 0, 0, 0);

    var upcoming = shows
      .filter(function (s) { return parseLocal(s.date) >= today; })
      .sort(function (a, b) {
      var d = parseLocal(a.date) - parseLocal(b.date);
      if (d !== 0) return d;
      // two sets on one night: earlier one first
      var at = [].concat(a.time || '')[0], bt = [].concat(b.time || '')[0];
      return String(at).localeCompare(String(bt), undefined, { numeric: true });
    });

    if (!upcoming.length) {
      // An empty calendar is not an embarrassment - to a booker it reads as
      // availability. Say so plainly rather than hiding the section.
      list.innerHTML =
        '<li class="shows-status">We&rsquo;re booking now. Confirmed dates appear here. ' +
        '<a href="#booking">Get yours on the calendar.</a></li>';
      return;
    }

    list.innerHTML = upcoming.map(function (s) {
      var d = parseLocal(s.date);
      var date = '<span class="show-day">' + DAYS[d.getDay()] + '</span>'
                 + '<span class="show-num">' + MONTHS[d.getMonth()] + ' '
                 + d.getDate() + '</span>';

      // Time always shows. An optional link sits beside it — a venue page,
      // a Facebook event, tickets, whatever the night calls for.
      var bits = [];
      if (s.time) {
        // a string, or an array when there's more than one set
        var times = Object.prototype.toString.call(s.time) === '[object Array]'
          ? s.time : [s.time];
        bits.push(times.map(esc).join('<span class="show-set-break"></span>'));
      }
      if (s.cover) bits.push('<span class="show-cover">' + esc(s.cover) + '</span>');
      var link = safeUrl(s.link), venueUrl = safeUrl(s.venueUrl),
          mapUrl = safeUrl(s.mapUrl), posterUrl = safeUrl(s.poster);
      if (link) {
        bits.push('<a href="' + esc(link) + '" target="_blank" ' +
                  'rel="noopener noreferrer">' + esc(s.linkText || 'Details') + '</a>');
      }
      var right = bits.join('<span class="show-sep">&middot;</span>');

      // Optional gig poster. Lazy — it is well below the fold, and the
      // width/height attributes reserve the box so nothing jumps as it loads.
      var poster = '';
      if (posterUrl) {
        var palt = s.posterAlt ||
          ('Poster for Jazz Circuit Riders at ' + s.venue + ', ' +
           MONTHS[d.getMonth()] + ' ' + d.getDate());
        poster =
          // The href stays real. JS turns the click into a lightbox; without
          // JS it still opens the poster rather than doing nothing at all.
          '<a class="show-poster" href="' + esc(posterUrl) + '" ' +
            'aria-label="' + esc(palt) + ' &ndash; enlarge">' +
            // alt="" on purpose: the link above already carries the description,
            // and a screen reader should not hear the same sentence twice.
            '<img src="' + esc(posterUrl) + '" alt="" ' +
                 'width="900" height="900" loading="lazy" decoding="async">' +
          '</a>';
      }

      return '<li class="show">' +
        '<span class="show-date">' + date + '</span>' +
        '<span class="show-venue">' +
          (venueUrl
            ? '<a href="' + esc(venueUrl) + '" target="_blank" rel="noopener noreferrer">'
              + esc(s.venue) + '</a>'
            : esc(s.venue)) +
          '<span class="show-city">' + esc(s.city) +
          // A street address only when there is one. Linked when a map URL
          // came with it, plain text when it did not - a wrong map pin is
          // worse than no pin.
          (s.address
            ? '<span class="show-addr">' +
                (mapUrl
                  ? '<a href="' + esc(mapUrl) + '" target="_blank" ' +
                    'rel="noopener noreferrer">' + esc(s.address) + '</a>'
                  : esc(s.address)) +
              '</span>'
            : '') +
          (s.note ? '<span class="show-note">' + esc(s.note) + '</span>' : '') +
        '</span>' +
        '</span>' +
        '<span class="show-right">' + right + '</span>' +
        poster +
      '</li>';
    }).join('');
  }

  /* ---- poster lightbox -------------------------------------------------
     Delegated off the list, so it works for rows that do not exist yet when
     this runs. If <dialog> is missing (old Safari), we leave the anchor
     alone and the poster opens normally - degraded, never dead. */
  (function () {
    var dlg = document.getElementById('lightbox');
    if (!dlg || typeof dlg.showModal !== 'function') return;

    var close = document.getElementById('lightbox-close');
    var img   = document.createElement('img');
    img.width = 900; img.height = 900;
    img.decoding = 'async';
    dlg.appendChild(img);

    list.addEventListener('click', function (e) {
      var a = e.target.closest ? e.target.closest('a.show-poster') : null;
      if (!a) return;
      // let cmd/ctrl/shift-click and middle-click do the normal thing
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      img.src = a.getAttribute('href');
      img.alt = (a.getAttribute('aria-label') || 'Gig poster')
                  .replace(/\s*[-–]\s*enlarge$/i, '');
      dlg.showModal();
    });

    close.addEventListener('click', function () { dlg.close(); });

    // clicking anywhere off the poster closes it, the way people expect
    dlg.addEventListener('click', function (e) {
      if (e.target !== img && e.target !== close) dlg.close();
    });

    // drop the src on close so a stale poster never flashes on the next open
    dlg.addEventListener('close', function () { img.removeAttribute('src'); });
  }());

  // A missing shows.json is obvious and harmless — you'll notice the dates
  // are wrong. A MALFORMED shows.json is the dangerous one: the site quietly
  // serves backup dates and looks perfectly fine. Only that case gets an alarm.
  fetch('shows.json', { cache: 'no-cache' })
    .then(function (r) {
      if (!r.ok) throw new Error('MISSING');
      return r.json().catch(function () { throw new Error('MALFORMED'); });
    })
    .then(render)
    .catch(function (err) {
      render(FALLBACK_SHOWS);

      if (err && err.message === 'MALFORMED') {
        console.error(
          'shows.json was found but could not be read — usually a missing or ' +
          'extra comma. The site is showing BACKUP dates until this is fixed.'
        );
      } else {
        console.info(
          'shows.json not loaded — showing sample dates. Normal in preview. ' +
          'On the live site, make sure shows.json sits next to index.html.'
        );
      }
    });

})();

