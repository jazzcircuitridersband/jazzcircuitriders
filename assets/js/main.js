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
     Nothing loads until a track is played. When one ends the next one
     starts, and the phone's lock screen gets play, pause and skip.
     ============================================================ */
  var tracks = Array.prototype.slice.call(document.querySelectorAll('.track'));
  var players = [];
  var current = null;      // the player that is playing, or null
  var finished = [];       // tracks heard all the way through
  var session = ('mediaSession' in navigator) ? navigator.mediaSession : null;

  function fmt(seconds) {
    if (!isFinite(seconds) || seconds < 0) seconds = 0;
    var m = Math.floor(seconds / 60);
    var s = Math.floor(seconds % 60);
    return m + ':' + (s < 10 ? '0' : '') + s;
  }

  tracks.forEach(function (track, index) {
    var btn = track.querySelector('.track-btn');
    var bar = track.querySelector('.track-bar');
    var time = track.querySelector('.track-time');
    var src = track.getAttribute('data-src');
    var titleEl = track.querySelector('.track-title');
    var subEl = track.querySelector('.track-sub');
    var label = titleEl ? titleEl.textContent.trim() : 'track';
    var total = time ? time.textContent.replace(/^Duration\s*/, '').trim() : '';
    var seeking = false;
    var audio = null;
    var player = {};

    function showTime(text) {
      time.innerHTML = '<span class="sr-only">Duration </span>' + text;
    }

    function build() {
      if (audio) return audio;
      audio = new Audio(src);
      audio.preload = 'auto';

      audio.addEventListener('loadedmetadata', function () {
        total = fmt(audio.duration);
        if (audio.paused) showTime(total);
      });

      audio.addEventListener('timeupdate', function () {
        if (!audio.duration || seeking) return;
        var pct = audio.currentTime / audio.duration * 100;
        bar.value = pct;
        bar.style.setProperty('--pct', pct + '%');
        showTime(fmt(audio.duration - audio.currentTime));
        if (session && session.setPositionState && current === player) {
          try {
            session.setPositionState({ duration: audio.duration, position: audio.currentTime,
                                       playbackRate: audio.playbackRate });
          } catch (e) { /* some browsers reject this mid-load */ }
        }
      });

      audio.addEventListener('ended', function () {
        if (finished.indexOf(src) === -1) finished.push(src);
        if (finished.length === tracks.length) {
          var enc = document.getElementById('encore');
          if (enc) enc.hidden = false;
        }
        reset();
        current = null;
        var next = players[index + 1];
        if (next) next.play();
        else if (session) session.playbackState = 'none';
      });

      audio.addEventListener('error', function () {
        track.classList.remove('playing');
        showTime('—');
        btn.disabled = true;
        btn.setAttribute('aria-label', label + ' is unavailable');
      });

      return audio;
    }

    function reset() {
      track.classList.remove('playing');
      bar.value = 0;
      bar.style.setProperty('--pct', '0%');
      btn.setAttribute('aria-label', 'Play ' + label);
      if (audio) audio.currentTime = 0;
      showTime(total);
    }

    player.play = function (from) {
      var a = build();
      if (current && current !== player) current.stop();
      if (typeof from === 'number') {
        if (a.readyState >= 1) a.currentTime = from * a.duration;
        else a.addEventListener('loadedmetadata', function once() {
          a.removeEventListener('loadedmetadata', once);
          a.currentTime = from * a.duration;
        });
      }
      a.play().then(function () {
        track.classList.add('playing');
        btn.setAttribute('aria-label', 'Pause ' + label);
        current = player;
        if (session) {
          session.playbackState = 'playing';
          if (window.MediaMetadata) {
            session.metadata = new MediaMetadata({
              title: label,
              artist: 'Jazz Circuit Riders',
              album: subEl ? subEl.textContent.trim() : ''
            });
          }
        }
      }).catch(function () {
        track.classList.remove('playing');
      });
    };

    player.pause = function () {
      if (!audio) return;
      audio.pause();
      track.classList.remove('playing');
      btn.setAttribute('aria-label', 'Play ' + label);
      if (session) session.playbackState = 'paused';
    };

    player.stop = function () {
      if (audio) audio.pause();
      reset();
      if (current === player) current = null;
    };

    player.seek = function (seconds) {
      if (audio && audio.duration) audio.currentTime = Math.max(0, Math.min(seconds, audio.duration));
    };

    player.isPaused = function () { return !audio || audio.paused; };
    players.push(player);

    btn.addEventListener('click', function () {
      if (current === player && !audio.paused) player.pause();
      else player.play();
    });

    bar.addEventListener('input', function () {
      seeking = true;
      bar.style.setProperty('--pct', bar.value + '%');
    });
    bar.addEventListener('change', function () {
      seeking = false;
      // Seeking a track that isn't playing yet starts it from that point.
      if (current !== player || !audio) player.play(bar.value / 100);
      else if (audio.duration) audio.currentTime = (bar.value / 100) * audio.duration;
    });
  });

  // Lock-screen and headphone controls.
  if (session) {
    var on = function (action, fn) {
      try { session.setActionHandler(action, fn); } catch (e) { /* unsupported action */ }
    };
    var at = function () { return current ? players.indexOf(current) : -1; };
    on('play', function () { (current || players[0]).play(); });
    on('pause', function () { if (current) current.pause(); });
    on('nexttrack', function () { var i = at(); if (players[i + 1]) players[i + 1].play(); });
    on('previoustrack', function () { var i = at(); if (i > 0) players[i - 1].play(); });
    on('seekto', function (d) { if (current && d.seekTime != null) current.seek(d.seekTime); });
  }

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
        // House style for ranges: a short dash, no spaces ("5–7 PM").
        bits.push(times.map(function (t) { return esc(String(t).replace(/\s*[-\u2013\u2014]\s*/g, '\u2013')); })
                       .join('<span class="show-set-break"></span>'));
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
     Opens gig posters from the shows list and flyers from the video captions.
     Delegated, so it works for rows that do not exist yet when this runs. If <dialog> is missing (old Safari), we leave the anchor
     alone and the poster opens normally - degraded, never dead. */
  (function () {
    var dlg = document.getElementById('lightbox');
    if (!dlg || typeof dlg.showModal !== 'function') return;

    var close = document.getElementById('lightbox-close');
    var img   = document.createElement('img');
    img.width = 900; img.height = 900;
    img.decoding = 'async';
    dlg.appendChild(img);
    var ownsEntry = false;   // true while the open picture has a history entry

    document.addEventListener('click', function (e) {
      var a = e.target.closest ? e.target.closest('a.show-poster, a.flyer-link') : null;
      if (!a) return;
      // let cmd/ctrl/shift-click and middle-click do the normal thing
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      img.src = a.getAttribute('href');
      img.alt = (a.getAttribute('aria-label') || a.textContent)
                  .replace(/\s*[-–]\s*enlarge$/i, '');
      // Safari doesn't focus a link when it is tapped. Do it here, so closing
      // puts a screen reader back on the link it came from.
      a.focus({ preventScroll: true });
      dlg.showModal();
      // A history entry, so the back button or back swipe closes the picture
      // instead of leaving the page.
      history.pushState({ lightbox: true }, '');
      ownsEntry = true;
    });

    window.addEventListener('popstate', function () {
      ownsEntry = false;
      if (dlg.open) dlg.close();
    });

    close.addEventListener('click', function () { dlg.close(); });

    // a tap anywhere closes it, the picture included
    dlg.addEventListener('click', function (e) {
      if (e.target !== close) dlg.close();
    });

    // drop the src on close so a stale poster never flashes on the next open
    dlg.addEventListener('close', function () {
      img.removeAttribute('src');
      // closed some other way than back: take our history entry off again
      if (ownsEntry) { ownsEntry = false; history.back(); }
    });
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

