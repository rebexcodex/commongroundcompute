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
 * Each comment adds a row to the "Site comments" tab and emails NOTIFY_EMAIL.
 * To show a comment on the site, tick "Approved to show" on its row. It only
 * appears if the commenter also said yes to showing it. The site picks up
 * approved comments within about five minutes. Emails are never shown.
 */

var COMMENTS_SHEET = 'Site comments';
var COMMENT_HEADERS = ['Received', 'Credit', 'Name', 'Email', 'Organization', 'Comment',
                       'OK to show publicly?', 'Approved to show', 'Shown name (optional)', 'Notes'];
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
  var okPublic = p.show_public === 'yes' ? 'Yes' : 'No';

  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var sh = commentsSheet_();
    sh.appendRow([new Date(), credit, name, email, clean_(p.organization, 200), comment, okPublic, false, '', '']);
    sh.getRange(sh.getLastRow(), 8).insertCheckboxes();
  } finally {
    lock.releaseLock();
  }

  MailApp.sendEmail({
    to: NOTIFY_EMAIL,
    replyTo: email,
    subject: '[Credit ' + credit + '] ' + name,
    body: 'Credit: ' + credit + '\nName: ' + name + '\nEmail: ' + email +
          '\nOrganization: ' + clean_(p.organization, 200) +
          '\nOK to show publicly: ' + okPublic +
          '\n\n' + comment +
          '\n\nTo show it on the site, tick "Approved to show" on its row in the "' + COMMENTS_SHEET + '" tab.'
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
    var rows = sh.getRange(2, 1, sh.getLastRow() - 1, COMMENT_HEADERS.length).getValues();
    rows.forEach(function (r) {
      if (r[6] !== 'Yes' || r[7] !== true) return;
      var when = r[0] instanceof Date ? Utilities.formatDate(r[0], 'UTC', 'yyyy-MM-dd') : '';
      out.push({ credit: String(r[1]), name: String(r[8] || r[2]), org: String(r[4] || ''),
                 date: when, comment: String(r[5]).replace(/^'/, '') });
    });
  }
  var body = JSON.stringify({ ok: true, comments: out });
  cache.put(COMMENTS_CACHE_KEY, body, 300);
  return ContentService.createTextOutput(body).setMimeType(ContentService.MimeType.JSON);
}

function commentsSheet_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(COMMENTS_SHEET);
  if (!sh) {
    sh = ss.insertSheet(COMMENTS_SHEET);
    sh.appendRow(COMMENT_HEADERS);
    sh.setFrozenRows(1);
    sh.getRange(1, 1, 1, COMMENT_HEADERS.length).setFontWeight('bold');
  }
  return sh;
}
