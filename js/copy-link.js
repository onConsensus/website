/* On Consensus — "Copy link" buttons on /follow/.
 *
 * Buttons carry the address in data-copy and stay hidden without
 * JavaScript, where the full address is shown beside each feed. A copy
 * reports in the page's role=status line; if the clipboard is unavailable
 * the address is offered in a prompt to copy by hand.
 */
(function () {
  'use strict';
  var buttons = document.querySelectorAll('[data-copy]');
  if (!buttons.length) return;
  var status = document.querySelector('[data-copy-status]');

  function report(name) {
    if (status) status.textContent = name + ' link copied. Paste it into your feed reader.';
  }

  Array.prototype.forEach.call(buttons, function (btn) {
    btn.hidden = false;
    btn.addEventListener('click', function () {
      var url = btn.getAttribute('data-copy');
      var name = btn.getAttribute('data-copy-name') || 'Feed';
      var fallback = function () { window.prompt('Copy this link:', url); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () { report(name); }, fallback);
      } else {
        fallback();
      }
    });
  });
})();
