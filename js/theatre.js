/* Theatre mode: a small button in the chat's bar folds the chat away and the player gets the
   whole window under the menu. The button on the right above it, or Esc, brings the chat back.
   Drop one <script src="js/theatre.js" defer></script> into a page with a chat. It adds both
   buttons itself, and css/main2.css has their look. Nothing gets moved or loaded again, only
   the sizes change, so the stream and the chat carry on. */
(function () {
  var REST_MS = 3000;   // where the button lies over the picture, it fades once the mouse has rested this long
  var root = document.documentElement;
  var player, hide, show, timer;

  function button(name, label, lines) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'theatre-btn ' + name;
    b.setAttribute('aria-label', label);   // for screen readers, nothing shows on hover
    b.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="' + lines + '"/></svg>';
    return b;
  }

  function isOn() {
    return root.classList.contains('theatre');
  }

  function wake() {
    if (!isOn()) return;
    show.classList.remove('resting');
    clearTimeout(timer);
    timer = setTimeout(function () {
      // Over a stream in a frame the page can't see the mouse, so there the button stays.
      if (!player.querySelector('#playerContainer iframe')) show.classList.add('resting');
    }, REST_MS);
  }

  function set(on, byKeyboard) {
    if (on === isOn()) return;
    root.classList.toggle('theatre', on);
    // Back to the top, where the Stream buttons are. On a phone held sideways the button is below the
    // player, so the page was scrolled down for it, and the menu would cover the Stream buttons.
    if (!on) window.scrollTo({ top: 0, behavior: 'instant' });
    // A mouse click leaves no button selected, so the space bar still pauses the stream.
    (on ? hide : show).blur();
    if (byKeyboard) (on ? show : hide).focus();
    wake();
  }

  // iPhones and iPads: Safari moves the page down a little when the phone is turned or zoomed out, or when
  // its address bar comes back, and then the menu covers the Stream buttons. If they were in full view
  // before, the page goes back to its top. A finger that scrolls the page always comes first.
  function stayAtTop() {
    if (!window.CSS || !CSS.supports('-webkit-touch-callout', 'none')) return;   // only they know this
    var GAP = 18;   // so far the page can move before the menu reaches the Stream buttons
    var atTop = window.pageYOffset < GAP, until = 0, scrolled = 0;

    function back() {
      if (Date.now() < until && window.pageYOffset > 0) window.scrollTo({ top: 0, behavior: 'instant' });
    }
    function settle() {
      if (!atTop || Date.now() - scrolled < 500) return;
      until = Date.now() + 1000;
      [0, 300, 900].forEach(function (ms) { setTimeout(back, ms); });
      back();
    }

    window.addEventListener('resize', settle);
    document.addEventListener('visibilitychange', settle);   // back from another tab
    window.addEventListener('scroll', function () {
      if (Date.now() < until) back();
      else if (!document.hidden) atTop = window.pageYOffset < GAP;
    }, { passive: true });
    document.addEventListener('touchmove', function () {
      scrolled = Date.now();
      until = 0;
    }, { passive: true, capture: true });
  }

  function start() {
    player = document.querySelector('.fullplayer');
    var header = player && player.querySelector('.chat-header');
    if (!header) return;

    hide = button('theatre-hide', 'Hide chat', 'M2 2.5v11M5.5 8H14M10 4l4 4-4 4');
    show = button('theatre-show', 'Show chat', 'M14 2.5v11M10.5 8H2M6 4L2 8l4 4');
    // (a click that comes from the keyboard has detail 0)
    hide.addEventListener('click', function (e) { set(true, !e.detail); });
    show.addEventListener('click', function (e) { set(false, !e.detail); });
    header.insertBefore(hide, header.firstChild);
    player.appendChild(show);
    stayAtTop();

    ['pointermove', 'pointerdown', 'keydown'].forEach(function (name) {
      document.addEventListener(name, wake, true);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !document.fullscreenElement) set(false);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
