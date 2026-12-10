# TreeTrack system QA report

**Run date:** 2026-12-10
**Scope:** Authentication, tree and catalog management, map, dashboard, reports, route safety, and responsive browser smoke checks.

| Test case | Expected result | Actual result | Status | Fix applied |
|---|---|---|---|---|
| Valid and invalid administrator login | Valid credentials create a session; invalid credentials receive a generic error. | `tests/test_auth.py`: successful login works; unknown user and bad password both show the same message. | PASS | None required. |
| Logout and protected routes | Logout ends the session; protected pages redirect anonymous users; login and health remain public. | Auth tests verify CSRF-protected logout, session clearing, protected dashboard/tree/settings routes, and public health/login. Report, map, species, and area tests also verify access control. | PASS | Added a read-only `/settings` page so existing account links resolve without exposing configuration controls. |
| Tree create, view, edit, delete, duplicate IDs, and references | Records persist; IDs remain unique; invalid or missing coordinates and invalid catalog references are rejected. | `tests/test_tree_inventory.py`: CRUD, generated unique IDs, invalid coordinates/references, and omitted-coordinate rejection passed. | PASS | Added an omitted-coordinate regression assertion; no application change was needed. |
| Species create/edit, duplicate prevention, referenced deletion | Catalog changes persist; duplicates are rejected; a used species cannot be deleted. | `tests/test_catalog_management.py`: create/edit, case-insensitive duplicate prevention, tree counts, and blocked/allowed deletion passed. | PASS | None required. |
| Area create/edit and referenced deletion | Area metadata persists; duplicates are rejected; a used area cannot be deleted. | `tests/test_catalog_management.py`: create/edit, duplicate prevention, tree association, and blocked/allowed deletion passed. | PASS | None required. |
| Map markers, popup, filters, and location picker | Stored locations appear; popup details/link work; filters update results; clicking/manual entry updates coordinates. Missing coordinates must not be saved or plotted. | Map tests and browser check passed: 1 live marker, popup Tree ID/details link, species-filter refresh, map click populated coordinates, and manual values appeared in status. Empty form shows the selection/manual-entry prompt; tree form rejects omitted coordinates. | PASS | None required; required coordinates and manual-entry fallback are already enforced. |
| Dashboard counts and distributions | Counts and grouped populations reflect database changes; empty data shows zero/empty states. | `tests/test_dashboard.py`: create/delete refresh, grouped species/area counts, percentages, empty state, and authentication passed. | PASS | None required. |
| Reports search, combined filters, pagination, and CSV | Search covers Tree ID/species/area; filters combine; dates validate; pages are limited; CSV contains all matching DB rows. | `tests/test_reports.py` passed. Live MySQL report rendered and CSV row count matched the unfiltered database count (1). CSV export includes all matches regardless of page. | PASS | Added spreadsheet-formula escaping for untrusted CSV text fields. |
| SQL injection and CSV formula handling | Search input is treated as data; spreadsheet-opened CSV text cannot execute a formula. | Injection-like and wildcard searches returned no unintended records; formula-leading text was prefixed safely in CSV tests. SQLAlchemy statements use bound expressions. | PASS | CSV formula-prefix protection added in `app/reports/routes.py`. |
| Query efficiency and database state | Aggregations should use database counts/grouping; large inventory views should paginate; no schema drift. | Reviewed dashboard/report `COUNT`/`GROUP BY`, tree-list pagination, and report CSV streaming (`yield_per=500`). `flask db check` reported no new upgrade operations. Map marker data and species/area detail lists currently load all matching records. | PASS WITH SCALE NOTE | No schema or query change needed for this scope. Consider server-side paging/viewport loading if those datasets grow substantially. |
| Route links and page rendering | Navigation destinations should resolve; protected pages should render after login. | Browser smoke check returned HTTP 200 for `/`, `/trees/`, `/trees/1`, `/species/`, `/areas/`, `/map/`, `/reports/`, `/settings`, and `/trees/new`. | PASS | Added the missing read-only Settings destination. |
| CSRF, session, and security settings | Mutating forms require CSRF; production cookies are secure; unauthorized access is denied. | Auth tests verify CSRF on login/logout and secure production cookie configuration. Tree/catalog mutations use Flask-WTF forms; global route guard protects non-public endpoints. | PASS | None required. |
| Responsive layout and JavaScript console | Main screens remain usable on mobile and have no JavaScript/page errors. | Browser check at 390px reported document width 375px (no horizontal overflow); cross-page smoke check and map/picker flows reported no console or page errors. A few OSM tile requests were canceled when navigating away. | PASS | None required. |
| Unused-code markers | No obvious unfinished TODO/FIXME markers in application or tests. | `rg 'TODO|FIXME' app tests` returned no matches; no dedicated unused-code analyzer was run. | PASS WITH NOTE | None. |
| Full automated suite and syntax | All tests and syntax checks pass. | `python -m unittest discover -s tests -v`: 28 tests passed. Python compile check, `node --check` for all four application scripts, `git diff --check`, and migration check passed. | PASS | None required. |

## Fixes made during QA

- Added a protected, read-only account settings page to resolve existing navigation links without introducing editable settings.
- Escaped formula-leading untrusted text in CSV exports.
- Added a regression check that missing latitude/longitude values are rejected.

## Notes

- The test run reports a non-failing WTForms deprecation warning about tuple-based `SelectField` choices.
- OpenStreetMap tile requests canceled during page navigation were browser request cancellations; no JavaScript console errors were observed.
