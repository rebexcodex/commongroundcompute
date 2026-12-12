# The rubric

Until v1.0, the **Google Sheet is the master copy** of the rubric. Everything in
this folder, and the rubric on the homepage, is generated from it. Don't edit
these files by hand: change the Sheet, then sync.

## What the sync does

`scripts/rubric_sync.py` reads a CSV of the Sheet's Credits tab and:

- writes `rubric/credits.csv` with the public columns only. The Sheet's
  internal **Comments** column, and any column not on the list in the script,
  is never written to the repo;
- updates the homepage (`index.html`): the `DATA` object, the prerendered
  pillar tables, the prerequisite count and the credit links in the
  "Where recent law already agrees" table;
- builds `rubric/index.html` and one page per credit (`rubric/pe1/` and so on),
  each with a comment thread and a "Suggest a change" link;
- adds the pages to `sitemap.xml`;
- prints checks: pillar totals that don't match, example scores for credits
  that no longer exist, and law-table IDs that no longer exist.

## How to sync

**From GitHub (no tools needed).** Actions tab, "Sync rubric from Google
Sheet", Run workflow. It opens a pull request; merging it publishes the change.
It reads the Sheet's public export tab from the `RUBRIC_CSV_URL` repository
variable.

**By hand.**

```
python3 scripts/rubric_sync.py --csv path/to/Credits.csv
```

Never commit a raw export of the Credits tab: it includes the internal Comments
column, and anything committed here is public, history included.

## Comments

Each credit page has two ways to comment:

- **A form, no account needed.** It posts to the review tracker's Apps Script
  (`form_endpoint` in `rubric/config.json`, the same web app as the homepage
  form), which adds a row to the "Site comments" tab. A comment appears on the
  page only if the commenter ticked the permission box and you tick
  "Approved to show". The page reads approved comments from the same web app
  (`doGet`), so they show within about five minutes, without a sync. The
  script is in `apps-script/credit-comments.gs`.
- **GitHub discussion**, folded under "Prefer to discuss on GitHub?".


Comments use [giscus](https://giscus.app), which stores each credit's thread in
GitHub Discussions, in the "Announcements" category (only maintainers and giscus can start threads there, so each credit keeps one thread). Until `repo_id` and
`category_id` are filled in `rubric/config.json`, the pages show a placeholder
pointing people to the comment form.

## At v1.0

The repo becomes the master. `rubric/credits.csv` is then edited directly (or
through pull requests), and the sync is run without `--csv`.
