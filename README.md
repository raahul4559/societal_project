# TreeTrack

TreeTrack is an administrator-facing tree inventory and monitoring application. It brings tree records, species, and management areas into one MySQL-backed workspace, with an interactive location map, live dashboard, searchable reports, and CSV export.

> **Demonstration data:** records created by `seed-demo` are illustrative examples. Their locations are marked `sample`, not surveyed. Do not present them as field observations.

## Project overview

### Problem statement

Tree inventories can be kept in separate spreadsheets, paper forms, or mapping tools. This makes it harder for a team to find a record, keep species and area information consistent, review tree locations, or produce a current population summary. TreeTrack demonstrates one way to centralize those tasks in a small web application.

This is a project problem statement, not a claim that a particular organization was surveyed or that the system has measured environmental impact.

### Objectives

- Maintain tree records linked to controlled species and area catalogs.
- Validate coordinates and distinguish surveyed, sample, and unverified locations.
- Support search, filters, map visualization, dashboard summaries, and reports.
- Provide administrator-only access, password hashing, CSRF protection, and database migrations.
- Demonstrate a reproducible local setup suitable for academic review.

### Features

- Administrator login/logout; no public registration.
- Tree create, view, update, delete, search, sorting, and pagination.
- Species and area catalog management with duplicate and in-use deletion checks.
- Leaflet/OpenStreetMap map with database-backed markers, filters, and a coordinate picker.
- Database-derived dashboard counts and population charts.
- Combined report search and filters, paginated inventory, population percentages, and streamed CSV export.
- Idempotent demonstration data seeding with clearly marked sample locations.

## Census data

The repository includes 701,016 trees from the July 2026 BBMP tree census, shown on the map and the dashboard. They are kept in their own table and do not appear in tree search, reports or CSV export.

After cloning, follow the setup below. After pulling into an existing setup, run:

```bash
python -m pip install -r requirements.txt
flask --app run.py db upgrade
python run.py
```

The first `python run.py` loads the census into the database before the server starts; later starts skip it. To load or reload it by hand, run `flask --app run.py load-census` (add `--force` to replace loaded rows), then restart the app.

The data license is **not confirmed**. Read [data/census/README.md](data/census/README.md) before reusing or republishing the data.

## Technology stack

| Layer | Technologies |
|---|---|
| Server | Python 3.10+ (Python 3.11 recommended), Flask |
| Persistence | MySQL 8.0.16+ (enforced `CHECK` constraints), Flask-SQLAlchemy, SQLAlchemy ORM, PyMySQL |
| Migrations | Flask-Migrate and Alembic |
| Forms and sessions | Flask-WTF/WTForms, Flask-Login |
| Browser UI | Jinja templates, HTML, custom CSS, vanilla JavaScript |
| Map | Leaflet and OpenStreetMap |
| Charts | Chart.js |
| Tests | Python `unittest`, SQLite fixtures, and local MySQL smoke checks |

Leaflet, Bootstrap Icons, web fonts, and Chart.js are loaded from public CDNs. The application does not bundle these browser assets, so a network connection is needed for the full map/chart styling and experience.

## Architecture

The application uses a Flask application factory in `app/__init__.py`. Feature areas are separated into blueprints for authentication, trees, species, areas, the map, and reports. Services contain database operations and aggregation logic; Jinja templates render server-provided data. SQLAlchemy models are migrated with Alembic rather than created at application startup.

```text
app/
  auth/                 login and logout
  trees/                tree forms and CRUD routes
  species/              species catalog routes
  areas/                area catalog routes
  map/                  map page and marker-data endpoint
  reports/              report filters and CSV endpoint
  models/               Admin, Species, Area, Tree, TreeObservation
  services/             inventory, catalog, dashboard, reporting queries
  templates/            shared shell and feature pages
  static/               CSS and browser JavaScript
migrations/             Alembic migration history
tests/                  automated application tests
config.py               environment-based configuration
run.py                  local Flask entry point
```

### Database structure

- **Admin**: unique username, password hash, display name, active status, timestamps.
- **Species**: unique scientific name, optional common name/family/description.
- **Area**: unique area code, name, optional description and geographical information.
- **Tree**: unique tree code, required species and area foreign keys, latitude/longitude, recording date, optional planted date and description, inventory status, location source, timestamps.
- **TreeObservation**: a tree observation recorded by an administrator, with timestamp, optional height/DBH, health status, and notes.

Species and areas are protected from deletion while trees reference them. Deleting a tree cascades its observations. Coordinates are range-checked by the application and database constraints.

```mermaid
erDiagram
  SPECIES ||--o{ TREE : classifies
  AREA ||--o{ TREE : contains
  TREE ||--o{ TREE_OBSERVATION : has
  ADMIN ||--o{ TREE_OBSERVATION : records
```

## macOS installation

These steps use Homebrew, a local MySQL service, and a Python virtual environment. Run them from the repository root in Terminal or VS Code's integrated terminal.

### 1. Install prerequisites

```bash
brew --version
brew install python@3.11 mysql
brew services start mysql
python3.11 --version
mysql --version
```

If Homebrew is not installed, install it using the instructions at [brew.sh](https://brew.sh/). On Apple Silicon, ensure Homebrew's `/opt/homebrew/bin` is on `PATH`; on Intel Macs, Homebrew commonly uses `/usr/local/bin`.

### 2. Create the local MySQL database and user

Open a MySQL shell:

```bash
mysql -u root -p
```

If this is a fresh Homebrew MySQL installation with no root password, press Enter when prompted. In the MySQL shell, create a database and an application-specific local account. Replace the password placeholder with a random password generated locally; use the same value in the database URL in the next step.

```sql
CREATE DATABASE treetrack
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
CREATE USER 'treetrack_user'@'127.0.0.1'
  IDENTIFIED BY 'REPLACE_WITH_A_LOCAL_RANDOM_PASSWORD';
GRANT ALL PRIVILEGES ON treetrack.*
  TO 'treetrack_user'@'127.0.0.1';
FLUSH PRIVILEGES;
EXIT;
```

Generate a local password, for example:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(24))'
```

Keep the generated value private. If a password contains URL-reserved characters, percent-encode it before placing it in `DATABASE_URL`.

### 3. Create and activate the Python environment

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The remaining commands below assume the virtual environment is active. If it is not, use the `.venv/bin/...` executable paths shown in the verification section.

### 4. Configure environment variables

Create a local environment file from the example:

```bash
cp .env.example .env
```

Edit `.env` in VS Code or another text editor. Replace `SECRET_KEY` with a random value of at least 32 characters and update `DATABASE_URL` with the MySQL password and database created above. One way to generate a secret key is:

```bash
python -c 'import secrets; print(secrets.token_hex(32))'
```

Use the development values for a local run:

```dotenv
APP_ENV=development
FLASK_DEBUG=1
SECRET_KEY=<your-random-secret-key>
DATABASE_URL=mysql+pymysql://treetrack_user:<your-url-safe-password>@127.0.0.1:3306/treetrack
SESSION_COOKIE_SECURE=false
PORT=5000
```

`.env` is excluded by `.gitignore`; never commit it or put real credentials in this README. `SESSION_COOKIE_SECURE=false` is for local HTTP only. `ProductionConfig` always enables secure session cookies and should be used behind HTTPS.

### 5. Initialize the database

Apply the committed migration history:

```bash
flask --app run.py db upgrade
flask --app run.py db current
```

Do not use `db.create_all()` as a replacement for migrations in a real installation.

### 6. Create a local demonstration account and data

For the academic demo, run:

```bash
flask --app run.py seed-demo
```

If `demo-admin` does not exist, the command prompts for a password without echoing it. Generate one locally with `python -c 'import secrets; print(secrets.token_urlsafe(24))'`, enter it at the prompt, and store it privately. The username is `demo-admin`; its password is the value you entered. The repository intentionally contains no working administrator credentials.

The seed command is idempotent. It creates four sample species, three sample areas, six sample trees, and one sample observation. All six locations are labelled `sample`, and their descriptions state that the coordinates are illustrative rather than field-surveyed.

The included demo species are English oak (`Quercus robur`), red maple
(`Acer rubrum`), littleleaf linden (`Tilia cordata`), and London plane
(`Platanus acerifolia`). The sample areas are `DEMO-CENTRAL` (Demonstration
Arboretum), `DEMO-RIVER` (Demonstration Riverside Grove), and `DEMO-SOUTH`
(Demonstration South Grove).

| Tree ID | Species | Area | Date recorded | Sample coordinates |
|---|---|---|---|---|
| `TT-DEMO-001` | English oak | `DEMO-CENTRAL` | 2026-01-15 | 40.712800, -74.006000 |
| `TT-DEMO-002` | Red maple | `DEMO-CENTRAL` | 2026-02-20 | 40.713200, -74.005000 |
| `TT-DEMO-003` | Littleleaf linden | `DEMO-RIVER` | 2026-03-05 | 40.714100, -74.004500 |
| `TT-DEMO-004` | English oak | `DEMO-SOUTH` | 2026-04-12 | 40.713800, -74.006700 |
| `TT-DEMO-005` | Red maple | `DEMO-RIVER` | 2026-05-18 | 40.714800, -74.005500 |
| `TT-DEMO-006` | London plane | `DEMO-SOUTH` | 2026-06-22 | 40.714700, -74.006200 |

These are illustrative map coordinates, not survey results.

To create a separate administrator account, use:

```bash
flask --app run.py create-admin \
  --username <your-username> \
  --display-name "Your Display Name"
```

The CLI prompts securely for a password. Passwords must be 12-128 characters. There is no public registration route.

For non-interactive demo seeding, set `SEED_ADMIN_PASSWORD` in the current shell environment before running `seed-demo`. Do not add that value to tracked files or publish it.

### 7. Run locally

```bash
python run.py
```

Open [http://127.0.0.1:5000/login](http://127.0.0.1:5000/login) and sign in with the locally created account. Stop the development server with Control-C.

The development server binds to `127.0.0.1`; it is not a production deployment configuration.

### 8. Verify and run tests

```bash
python -m unittest discover -s tests -v
flask --app run.py db check
```

The tests use isolated SQLite databases. The application itself is configured for MySQL. A database check reporting “No new upgrade operations detected” means the current models match the migration history.

The final preparation also exercised migrations, demo seeding, login, dashboard, map, and reports on a new temporary MySQL schema, then removed that schema. This used the existing local Python environment; it was not a deployment test or a separate virtual-environment dependency reinstall. See [QA_REPORT.md](QA_REPORT.md) for the recorded results.

## Demonstration workflow

1. Sign in as `demo-admin` using the password generated during local seeding.
2. Review the four species and three areas in their catalogs.
3. Open Tree Inventory and review the six `TT-DEMO-*` records. Treat their map locations as sample only.
4. Open Interactive Map, inspect a marker popup, and filter by species or area.
5. Add a tree using a sample/illustrative location only if demonstrating the form; do not mark it surveyed unless verified in the field.
6. Review Dashboard totals and distributions.
7. Open Statistics & Reports, combine a search with species/area/date filters, then download the matching CSV.
8. Log out.

## Screenshots

No screenshots are committed yet. For a submission, capture genuine local application screens after running the setup above and add them under `docs/screenshots/`. Suggested captures are:

- Dashboard with database-derived summary cards and charts.
- Tree inventory and the interactive map with a sample marker popup.
- Statistics & Reports with filters and population tables.

Label any seeded map positions as sample data in captions. Do not use generated screenshots or sample locations as evidence of surveyed trees.

## Academic documentation

See [docs/academic-report.md](docs/academic-report.md) for the problem framing, proposed system, architecture, database design, methodology, expected outcomes, societal applications, SDG 15 connection, limitations, and future scope.

See [QA_REPORT.md](QA_REPORT.md) for the last system QA matrix, executed checks, and known scalability notes.

## Limitations and future enhancements

- This is a local academic application, not a deployed or production-hardened service.
- The map and browser libraries depend on public CDN/OpenStreetMap access.
- The seed dataset is illustrative; real inventories require verified field records.
- Map and species/area detail views currently load all matching records. Very large deployments may need viewport queries or additional pagination.
- Tree observations have a database model and demonstration seed but no dedicated observation-management interface.
- Future work could add role-based access, field-device/offline capture, verified GIS boundaries, observation workflows, backup/audit tools, additional report formats, and larger-dataset map strategies.
