# TreeTrack: Tree Inventory and Monitoring System

## Abstract

TreeTrack is a web-based academic project for organizing tree inventory records and presenting them through searchable lists, species and area summaries, a location map, and CSV reports. The system uses a Flask application with a MySQL relational database and administrator-only access. It distinguishes field-surveyed, sample, and unverified location provenance so demonstration coordinates are not presented as verified observations.

This document describes the project design and expected use. It does not claim that a field study, organizational deployment, user-impact evaluation, or environmental-impact measurement has been conducted.

## 1. Problem identification

Tree inventory information may be distributed across spreadsheets, paper forms, and separate mapping tools. In that arrangement, staff can face repeated data entry, inconsistent species or area labels, and extra effort when searching for a tree or compiling population summaries. Location information also needs a clear provenance so that illustrative or unverified coordinates are not mistaken for field observations.

TreeTrack addresses this as a software design problem: provide one database-backed interface for tree records, catalog references, location review, and basic reporting. The problem statement is a project motivation and has not been validated through a formal needs assessment.

## 2. Existing-system context

The comparison baseline is a general manual or disconnected workflow in which records are maintained in separate files or tools. Such workflows can be flexible for small teams but may require manual reconciliation and report preparation.

No named organization, existing product, or measured baseline was evaluated for this project. The statements above describe the type of workflow the proposed application is intended to support; they are not results of a comparative study.

## 3. Proposed system and objectives

The proposed system centralizes tree records and their species and area references in a relational database. Administrators can maintain records through protected forms, inspect locations on a map, review database-derived counts, and generate filtered CSV exports.

Project objectives:

1. Store tree, species, area, administrator, and observation information with relational keys and constraints.
2. Validate coordinates, dates, and catalog selections before saving records.
3. Support administrator authentication, secure password hashing, CSRF protection, and protected application routes.
4. Provide map visualization and location picking without a paid mapping API.
5. Produce counts and population summaries from database queries rather than hard-coded values.
6. Make demonstration data and its location provenance explicit.

## 4. System architecture

TreeTrack follows a Flask application-factory structure. The application factory configures extensions and registers blueprints. Feature blueprints handle HTTP routing and forms; service modules contain database operations and report queries; SQLAlchemy models define the relational schema; Jinja templates render pages; small JavaScript modules handle map interactions, navigation, and chart rendering.

```text
Browser
  |-- HTML forms and authenticated page requests
  |-- Leaflet/OpenStreetMap map and Chart.js visualizations
  v
Flask application factory
  |-- auth blueprint
  |-- tree, species, and area blueprints
  |-- map and report blueprints
  |-- inventory, catalog, dashboard, and reporting services
  v
SQLAlchemy ORM
  v
MySQL database <---- Alembic migration history
```

The application uses Flask-Login for session identity, Flask-WTF for forms and CSRF tokens, Flask-SQLAlchemy/SQLAlchemy for persistence, PyMySQL as the MySQL driver, and Flask-Migrate/Alembic for schema changes. The browser interface uses Jinja, custom CSS, and vanilla JavaScript; Leaflet and Chart.js are loaded from public CDNs.

## 5. Database design

| Entity | Purpose | Important fields and relationships |
|---|---|---|
| `admins` | Provisioned administrator accounts. | Unique username, password hash, display name, active flag, timestamps. |
| `species` | Species catalog. | Unique scientific name, optional common name, family, and description. One species can classify many trees. |
| `areas` | Managed geographical-area catalog. | Unique code, name, description, optional geographical information. One area can contain many trees. |
| `trees` | Main inventory entity. | Unique tree code; required species and area foreign keys; latitude, longitude, recording date, optional planted date/description, inventory status, location source, timestamps. |
| `tree_observations` | Repeated measurements or condition notes for a tree. | Tree foreign key, recording administrator, observation time, optional height/DBH, health status, and notes. |

Relationships and integrity rules:

- Each tree references one existing species and one existing area.
- Species and areas cannot be deleted while referenced by trees.
- Tree deletion cascades to its observations; an administrator referenced by an observation is protected by a foreign-key restriction.
- Tree codes, scientific species names, area codes, and administrator usernames are unique.
- Coordinate values are validated to latitude `[-90, 90]` and longitude `[-180, 180]`; the database also has range constraints.
- `location_source` distinguishes `surveyed`, `sample`, and `unverified`; demonstration records use `sample`.

```mermaid
erDiagram
  ADMIN ||--o{ TREE_OBSERVATION : records
  TREE ||--o{ TREE_OBSERVATION : has
  SPECIES ||--o{ TREE : classifies
  AREA ||--o{ TREE : contains
```

Schema evolution is managed through the migration files in `migrations/versions/`. A fresh installation applies these migrations with `flask --app run.py db upgrade`.

## 6. Implementation methodology

The application was implemented incrementally, with each stage extending the prior foundation:

1. Configure the development environment, application factory, settings, and health endpoint.
2. Add relational models, MySQL connectivity, and schema migrations.
3. Build the shared responsive interface and administrator authentication.
4. Implement tree inventory CRUD, species/area catalog management, and validation.
5. Add the Leaflet map, marker-data endpoint, and clickable location picker.
6. Add aggregate dashboard queries, charts, advanced reports, and CSV export.
7. Run automated tests, browser smoke checks, migration checks, and a fresh-schema setup verification.

The implementation uses server-side SQLAlchemy queries, foreign-key constraints, form validation, explicit route protection, and automated tests. The demo seeder is repeatable and labels all seeded tree locations as sample data.

## 7. Expected outcomes

The expected software outcomes are:

- A searchable, persistent inventory with relationships to species and areas.
- A map view that displays saved coordinates and identifies sample versus surveyed provenance.
- Dashboard and report summaries that change with database contents.
- Filtered inventory exports with appropriate columns.
- A reproducible local installation path for an academic demonstration.

These are functional expectations, not claims of improved canopy coverage, biodiversity, carbon storage, maintenance response time, or other measured environmental or operational outcomes.

## 8. Societal applications

If populated with verified and maintained records, a system of this kind could support municipal forestry staff, campus grounds teams, park managers, community tree groups, or researchers in organizing inventories and locating records. Search and summaries could help users prepare work lists or identify where additional surveying is needed.

These are possible applications. TreeTrack does not itself conduct surveys, determine tree health automatically, recommend treatment, or guarantee that records are complete or accurate.

## 9. Connection to Sustainable Development Goal 15

The project has a thematic connection to United Nations Sustainable Development Goal 15, “Life on Land,” because organized tree and location information can support the monitoring and management of terrestrial vegetation. A reliable inventory may be one input to local planning and conservation work.

The application does not certify SDG compliance and has not measured progress toward an SDG target. Any such use would require verified field data, clear sampling methods, appropriate spatial coverage, and an evaluation process. Reference: [United Nations, Goal 15](https://sdgs.un.org/goals/goal15).

## 10. Verification and limitations

Verification is limited to the commands and test results recorded in the repository's [QA report](../QA_REPORT.md). Tests exercise authentication, CRUD behavior, catalog constraints, map data, reports, and dashboard aggregation. A fresh temporary MySQL schema was migrated, seeded, and smoke-tested locally; this is not a deployment test.

Known limitations:

- Demonstration records are illustrative and are not field-surveyed data.
- The application has a single administrator access model and no public registration or role hierarchy.
- Tree observations are represented in the database and demo seed but do not yet have a dedicated user-facing management module.
- Map tiles and browser libraries require network access to third-party services.
- Map marker data and species/area detail lists load all matching rows; very large inventories may need viewport loading or additional pagination.
- No production deployment, backup/restore procedure, formal security penetration test, accessibility certification, or user study is claimed.

## 11. Future scope

Possible future work includes role-based permissions, an observation-management workflow, mobile/offline field capture, verified GPS/GIS boundaries, configurable map layers, server-side or viewport map queries, expanded exports, audit history, scheduled database backups, and a user evaluation with documented requirements and outcome measures.
