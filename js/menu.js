/* On Consensus — phone Menu sheet and appearance control.
 *
 * Progressive enhancement over _includes/site-menu.html:
 *   · Without JS the Menu link opens the sheet through `:target`.
 *   · With JS the sheet is a modal dialog. Opening moves focus to Close,
 *     the rest of the page becomes inert, Tab is contained, Escape closes,
 *     and focus returns to the control that opened it. The sheet closes on
 *     its own when the viewport widens past the phone breakpoint, where the
 *     broadsheet masthead takes over.
 *   · The System / Light / Dark control writes `data-theme` on <html> and
 *     remembers the choice in localStorage (no cookies, nothing sent).
 *   · On the front page the bar's 24px wordmark stays hidden until the
 *     large home wordmark scrolls out of view.
 */
(function () {
  'use strict';

  var root = document.documentElement;
  var sheet = document.querySelector('[data-site-menu]');
  var openers = document.querySelectorAll('[data-menu-open]');
  var closeBtn = sheet && sheet.querySelector('[data-menu-close]');
  var phone = window.matchMedia('(max-width: 47.99em)');
  var returnTo = null;
  var inerted = [];

  root.classList.add('has-js');

  // ---------------------------------------------------------------------------
  // Appearance
  // ---------------------------------------------------------------------------
  var THEME_KEY = 'oc-theme';

  function storedTheme() {
    try { return localStorage.getItem(THEME_KEY) || 'auto'; } catch (_) { return 'auto'; }
  }

  function applyTheme(value) {
    if (value !== 'light' && value !== 'dark') value = 'auto';
    root.setAttribute('data-theme', value);
    try {
      if (value === 'auto') localStorage.removeItem(THEME_KEY);
      else localStorage.setItem(THEME_KEY, value);
    } catch (_) { /* private mode: the choice lasts for this page only */ }
  }

  var themeControl = document.querySelector('[data-theme-control]');
  if (themeControl) {
    var current = storedTheme();
    var radios = themeControl.querySelectorAll('input[type="radio"]');
    for (var i = 0; i < radios.length; i++) {
      radios[i].checked = radios[i].value === current;
      radios[i].addEventListener('change', function (e) {
        if (e.target.checked) applyTheme(e.target.value);
      });
    }
    var group = themeControl.closest('[data-requires-js]');
    if (group) group.hidden = false;
  }

  if (!sheet) return;

  // ---------------------------------------------------------------------------
  // Menu dialog
  // ---------------------------------------------------------------------------
  function focusables() {
    return Array.prototype.filter.call(
      sheet.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])'),
      function (el) { return el.offsetParent !== null || el === document.activeElement; }
    );
  }

  function setInert(on) {
    if (on) {
      inerted = [];
      var kids = document.body.children;
      for (var i = 0; i < kids.length; i++) {
        var el = kids[i];
        if (el === sheet || el.contains(sheet) || el.tagName === 'SCRIPT') continue;
        if (el.hasAttribute('inert')) continue;
        el.setAttribute('inert', '');
        inerted.push(el);
      }
    } else {
      for (var j = 0; j < inerted.length; j++) inerted[j].removeAttribute('inert');
      inerted = [];
    }
  }

  function isOpen() { return sheet.classList.contains('is-open'); }

  function syncOpeners(open) {
    for (var i = 0; i < openers.length; i++) {
      openers[i].setAttribute('aria-expanded', open ? 'true' : 'false');
    }
  }

  function openMenu(trigger) {
    if (isOpen()) return;
    returnTo = trigger || document.activeElement;
    sheet.classList.add('is-open');
    root.classList.add('is-menu-open');
    syncOpeners(true);
    setInert(true);
    (closeBtn || sheet).focus();
  }

  function closeMenu(restoreFocus) {
    if (!isOpen()) return;
    sheet.classList.remove('is-open');
    root.classList.remove('is-menu-open');
    syncOpeners(false);
    setInert(false);
    if (restoreFocus !== false && returnTo && typeof returnTo.focus === 'function') {
      returnTo.focus();
    }
    returnTo = null;
  }

  for (var k = 0; k < openers.length; k++) {
    var opener = openers[k];
    opener.setAttribute('role', 'button');
    opener.setAttribute('aria-haspopup', 'dialog');
    opener.setAttribute('aria-expanded', 'false');
    opener.addEventListener('click', function (e) {
      e.preventDefault();
      openMenu(e.currentTarget);
    });
    opener.addEventListener('keydown', function (e) {
      if (e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault();
        openMenu(e.currentTarget);
      }
    });
  }

  if (closeBtn) {
    closeBtn.setAttribute('role', 'button');
    closeBtn.setAttribute('aria-label', 'Close menu');
    closeBtn.addEventListener('click', function (e) {
      e.preventDefault();
      closeMenu();
    });
    closeBtn.addEventListener('keydown', function (e) {
      if (e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault();
        closeMenu();
      }
    });
  }

  sheet.addEventListener('keydown', function (e) {
    if (!isOpen()) return;
    if (e.key === 'Escape' || e.key === 'Esc') {
      e.preventDefault();
      closeMenu();
      return;
    }
    if (e.key !== 'Tab') return;
    var items = focusables();
    if (!items.length) return;
    var first = items[0];
    var last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  });

  // Following a link inside the sheet: close without stealing focus back, so
  // in-page anchors land where they point.
  sheet.addEventListener('click', function (e) {
    var link = e.target.closest && e.target.closest('a[href]');
    if (link && link !== closeBtn) closeMenu(false);
  });

  function onBreakpoint() {
    if (!phone.matches) closeMenu(false);
  }
  if (phone.addEventListener) phone.addEventListener('change', onBreakpoint);
  else if (phone.addListener) phone.addListener(onBreakpoint);

  // A no-JS style visit to /…#site-menu (e.g. a shared link) opens the
  // dialog properly rather than through :target alone.
  if (window.location.hash === '#site-menu' && phone.matches) {
    if (window.history && history.replaceState) {
      history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    openMenu(openers[0]);
  }

  // ---------------------------------------------------------------------------
  // Front page: reveal the bar wordmark once the large one has scrolled away.
  // ---------------------------------------------------------------------------
  var barMark = document.querySelector('[data-bar-wordmark]');
  var homeMark = document.querySelector('[data-home-wordmark]');
  if (barMark && homeMark && 'IntersectionObserver' in window) {
    root.classList.add('has-home-wordmark');
    new IntersectionObserver(function (entries) {
      var visible = entries[0].isIntersecting;
      barMark.classList.toggle('is-revealed', !visible);
    }, { rootMargin: '-56px 0px 0px 0px' }).observe(homeMark);
  }
})();

// Keep the desktop publication menus mutually exclusive and dismissible.
(function () {
  var menus = Array.from(document.querySelectorAll('.masthead__library, .masthead__follow'));
  function dismiss(event) {
    menus.forEach(function (menu) {
      if (menu.open && !menu.contains(event.target)) menu.open = false;
    });
  }
  document.addEventListener('focusin', dismiss);
  document.addEventListener('click', dismiss);
  menus.forEach(function (menu) {
    menu.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && menu.open) {
        e.preventDefault();
        menu.open = false;
        menu.querySelector('summary').focus();
      }
    });
  });
})();
