/**
 * Common Ground Compute: comments on rubric credits, without a GitHub account.
 *
 * Add this as a second file in the review tracker's Apps Script project
 * (next to the contact form script), then:
 *   1. In the contact form script, make this the first line inside doPost(e):
 *        if (e && e.parameter && e.parameter.form_type === 'credit_comment') return creditComment_(e);
 *   2. Deploy > Manage deployments > Edit (pencil) > Version: New version > Deploy.
 *      Keep the same deployment so the web app URL doesn't change.
 *
 * Each comment adds a row to the "Feedback log" tab (Source: "Website form",
 * Credit or section: the credit ID) and emails NOTIFY_EMAIL.
 * Columns are found by their header, so you can move, add or delete columns.
 * Don't rename the headers listed in FORM_HEADERS (text in brackets after a
 * header is ignored).
 * To show a comment on the site, tick "Approved to show" on its row. It only
 * appears if the commenter also said yes to showing it. The site picks up
 * approved comments within about five minutes. Emails are never shown.
 */

// Comments go to the "Feedback log" tab. These are the headers the form fills in;
// any other column in the tab is left alone.
var COMMENTS_SHEET = 'Feedback log';
var FORM_HEADERS = ['#', 'Date Received', 'Source', 'From', 'Credit or section', 'Feedback',
                    'Name', 'Email', 'Organization', 'OK to show publicly?', 'Approved to show', 'Done?'];
var COMMENTS_CACHE_KEY = 'approved-credit-comments';

function creditComment_(e) {
  var p = (e && e.parameter) || {};
  if (p._gotcha) return json_({ ok: true });

  var credit = String(p.credit || '').trim().toUpperCase();
  if (!/^[A-Z]{1,2}(-P)?\d{1,2}$/.test(credit)) return json_({ ok: false, error: 'unknown credit' });
  var name = clean_(p.name, 200);
  var email = clean_(p.email, 200);
  var comment = clean_(p.message, 5000);
  if (!name || !email || !comment) return json_({ ok: false, error: 'missing fields' });
  var org = clean_(p.organization, 200);
  var okPublic = p.show_public === 'yes' ? 'Yes' : 'No';

  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var sh = logSheet_();
    var cols = columns_(sh);
    var row = nextRow_(sh, cols);
    var num = nextNumber_(sh, cols);
    var values = {
      '#': num, 'Date Received': new Date(), 'Source': 'Website form', 'From': name,
      'Credit or section': credit, 'Feedback': comment, 'Name': name, 'Email': email,
      'Organization': org, 'OK to show publicly?': okPublic, 'Approved to show': false, 'Done?': false
    };
    FORM_HEADERS.forEach(function (h) {
      if (!cols[h]) return;
      var cell = sh.getRange(row, cols[h]);
      cell.setValue(values[h]);
      if (values[h] === false) cell.insertCheckboxes();
    });
  } finally {
    lock.releaseLock();
  }

  MailApp.sendEmail({
    to: NOTIFY_EMAIL,
    replyTo: email,
    subject: '[Credit ' + credit + '] ' + name,
    body: 'Credit: ' + credit + '\nName: ' + name + '\nEmail: ' + email +
          '\nOrganization: ' + org +
          '\nOK to show publicly: ' + okPublic +
          '\n\n' + comment +
          '\n\nLogged as #' + num + ' in the "' + COMMENTS_SHEET + '" tab. To show it on the site, tick "Approved to show" on that row.'
  });
  return json_({ ok: true });
}

/** Approved comments, for the rubric pages. Only public fields, never emails. */
function doGet(e) {
  var cache = CacheService.getScriptCache();
  var hit = cache.get(COMMENTS_CACHE_KEY);
  if (hit) return ContentService.createTextOutput(hit).setMimeType(ContentService.MimeType.JSON);

  var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(COMMENTS_SHEET);
  var out = [];
  if (sh && sh.getLastRow() > 1) {
    var cols = columns_(sh);
    // If a column this needs is missing, show nothing rather than the wrong thing.
    var ready = ['Date Received', 'Credit or section', 'Feedback', 'Name', 'Organization',
                 'OK to show publicly?', 'Approved to show'].every(function (h) { return cols[h]; });
    var rows = ready ? sh.getRange(2, 1, sh.getLastRow() - 1, sh.getLastColumn()).getValues() : [];
    rows.forEach(function (r) {
      var get = function (h) { return r[cols[h] - 1]; };
      if (get('OK to show publicly?') !== 'Yes' || get('Approved to show') !== true) return;
      var d = get('Date Received');
      out.push({
        credit: String(get('Credit or section')),
        name: String(get('Name')),
        org: String(get('Organization') || ''),
        date: d instanceof Date ? Utilities.formatDate(d, 'UTC', 'yyyy-MM-dd') : '',
        comment: String(get('Feedback')).replace(/^'/, '')
      });
    });
  }
  var body = JSON.stringify({ ok: true, comments: out });
  cache.put(COMMENTS_CACHE_KEY, body, 300);
  return ContentService.createTextOutput(body).setMimeType(ContentService.MimeType.JSON);
}

function logSheet_() {
  var sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(COMMENTS_SHEET);
  if (!sh) throw new Error('No "' + COMMENTS_SHEET + '" tab');
  // Add any missing form column after the last one, so no answer is lost.
  var cols = columns_(sh);
  FORM_HEADERS.forEach(function (h) {
    if (!cols[h]) sh.getRange(1, sh.getLastColumn() + 1).setValue(h).setFontWeight('bold');
  });
  return sh;
}

// Header text -> column number. "Source (form, doc, call)" counts as "Source".
function columns_(sh) {
  var cols = {};
  sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].forEach(function (h, i) {
    h = String(h).replace(/\s*\(.*\)\s*$/, '').trim();
    if (h && !cols[h]) cols[h] = i + 1;
  });
  return cols;
}

// First row whose "From" and "Feedback" cells are both empty (the log has
// pre-filled empty rows with checkboxes), or the row after the last one.
function nextRow_(sh, cols) {
  var last = sh.getLastRow();
  if (last < 2) return 2;
  var rows = sh.getRange(2, 1, last - 1, sh.getLastColumn()).getValues();
  for (var i = 0; i < rows.length; i++) {
    if (!rows[i][cols['From'] - 1] && !rows[i][cols['Feedback'] - 1]) return i + 2;
  }
  return last + 1;
}

function nextNumber_(sh, cols) {
  var last = sh.getLastRow();
  if (last < 2) return 1;
  var max = 0;
  sh.getRange(2, cols['#'], last - 1, 1).getValues().forEach(function (r) {
    var n = Number(r[0]);
    if (n > max) max = n;
  });
  return max + 1;
}
