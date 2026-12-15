// Money display for the active league. MONEY_UNIT ("M" or "K") is set by base.html from the
// league minimum salary; values passed in are dollars. Mirrors statsplusplus.utils.formatting.
(function () {
  var unit = function () { return window.MONEY_UNIT || 'M'; };

  // Any dollar amount, scale-free: $1.2M, $150K, $825 (same as the `money` filter).
  window.spFmtMoney = function (v) {
    if (v == null) return '—';
    var a = Math.abs(v);
    if (a >= 1e6) return '$' + (v / 1e6).toFixed(1) + 'M';
    if (a >= 1e3) return '$' + (v / 1e3).toFixed(0) + 'K';
    return '$' + Math.round(v).toLocaleString('en-US');
  };

  // A summed value (surplus) in the league's unit (same as the `surplus` filter).
  window.spFmtUnit = function (v) {
    if (v == null) return '—';
    if (unit() === 'K') return Math.abs(v) < 1e4 ? '$' + Math.round(v).toLocaleString('en-US') : '$' + (v / 1e3).toLocaleString('en-US', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + 'K';
    return '$' + (Math.round(v / 1e5) / 10) + 'M';
  };

  // Signed, for trade balances: +$1.2M, -$42.5K.
  window.spFmtSigned = function (v) {
    var sign = v >= 0 ? '+' : '-';
    var a = Math.abs(v);
    if (unit() === 'K') return sign + (a < 1e4 ? '$' + Math.round(a).toLocaleString('en-US') : '$' + (a / 1e3).toLocaleString('en-US', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + 'K');
    return sign + '$' + (a / 1e6).toFixed(1) + 'M';
  };

  // Draft-board value: a dash for nothing, finer steps for small values.
  window.spFmtDraft = function (v) {
    if (!v || v <= 0) return '—';
    if (unit() === 'K') return v < 1e4 ? '$' + Math.round(v).toLocaleString('en-US') : '$' + (v / 1e3).toLocaleString('en-US', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + 'K';
    var m = v / 1e6;
    if (m >= 100) return '$' + m.toFixed(0) + 'M';
    if (m >= 1) return '$' + m.toFixed(1) + 'M';
    if (m >= 0.01) return '$' + Math.round(m * 1000) + 'K';
    return '$' + (m * 1000).toFixed(1) + 'K';
  };
})();
