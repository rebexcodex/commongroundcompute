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
 * Credit or section: the credit ID) and emails NOTIFY_EMAIL. Name, email,
 * organization and the show-publicly answer go in columns L to P.
 * To show a comment on the site, tick "Approved to show" on its row. It only
 * appears if the commenter also said yes to showing it. The site picks up
 * approved comments within about five minutes. Emails are never shown.
 */

// Comments go to the "Feedback log" tab. Columns A to K are the existing log;
// the form also fills these extra columns to the right of "Done?".
var COMMENTS_SHEET = 'Feedback log';
var LOG_HEADERS = ['#', 'Date Received', 'Source (form, doc, call, email)', 'From', 'Credit or section',
                   'Feedback (short summary)', 'Decision', 'Why', 'Changed in version', 'Owner', 'Done?',
                   'Name', 'Email', 'Organization', 'OK to show publicly?', 'Approved to show'];
var COL = {}; LOG_HEADERS.forEach(function (h, i) { COL[h] = i + 1; });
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
    var row = nextRow_(sh);
    var num = nextNumber_(sh);
    var values = [num, new Date(), 'Website form', name, credit, comment, '', '', '', '', false,
                  name, email, org, okPublic, false];
    sh.getRange(row, 1, 1, values.length).setValues([values]);
    sh.getRange(row, COL['Done?']).insertCheckboxes();
    sh.getRange(row, COL['Approved to show']).insertCheckboxes();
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
    var rows = sh.getRange(2, 1, sh.getLastRow() - 1, LOG_HEADERS.length).getValues();
    rows.forEach(function (r) {
      if (r[COL['OK to show publicly?'] - 1] !== 'Yes' || r[COL['Approved to show'] - 1] !== true) return;
      var d = r[COL['Date Received'] - 1];
      out.push({
        credit: String(r[COL['Credit or section'] - 1]),
        name: String(r[COL['Name'] - 1]),
        org: String(r[COL['Organization'] - 1] || ''),
        date: d instanceof Date ? Utilities.formatDate(d, 'UTC', 'yyyy-MM-dd') : '',
        comment: String(r[COL['Feedback (short summary)'] - 1]).replace(/^'/, '')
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
  // Add the extra headers if they are missing; never touch existing ones.
  for (var i = 0; i < LOG_HEADERS.length; i++) {
    var cell = sh.getRange(1, i + 1);
    if (!cell.getValue()) cell.setValue(LOG_HEADERS[i]).setFontWeight('bold');
  }
  return sh;
}

// First row whose "From" and "Feedback" cells are both empty (the log has
// pre-filled empty rows with checkboxes), or the row after the last one.
function nextRow_(sh) {
  var last = sh.getLastRow();
  if (last < 2) return 2;
  var vals = sh.getRange(2, COL['From'], last - 1, 3).getValues();
  for (var i = 0; i < vals.length; i++) {
    if (!vals[i][0] && !vals[i][2]) return i + 2;
  }
  return last + 1;
}

function nextNumber_(sh) {
  var last = sh.getLastRow();
  if (last < 2) return 1;
  var nums = sh.getRange(2, 1, last - 1, 1).getValues();
  var max = 0;
  nums.forEach(function (r) { var n = Number(r[0]); if (n > max) max = n; });
  return max + 1;
}
