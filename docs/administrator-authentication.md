# Administrator authentication

TreeTrack has no public registration route. The login form accepts provisioned
administrator accounts only; passwords are stored as Werkzeug password hashes.
Login and logout forms require CSRF tokens, and application routes are protected
by default. `/login`, `/health`, and static assets are the only public endpoints.

## Create the first administrator

Activate the virtual environment, configure `SECRET_KEY` and `DATABASE_URL` in
the ignored local `.env`, and apply database migrations:

```bash
source .venv/bin/activate
flask --app run.py db upgrade
flask --app run.py create-admin
```

The CLI prompts for a username and display name, then prompts twice for a
password without echoing it. Passwords must be 12-128 characters. The CLI
refuses duplicate usernames and does not print passwords. Do not put an
administrator password in shell arguments, source files, or `.env`.

Start the application and visit `http://127.0.0.1:5000/login`:

```bash
python run.py
```

## Session and deployment settings

Sessions use HTTP-only, `SameSite=Lax` cookies and a 30-minute rolling lifetime.
The development configuration permits local HTTP. The production configuration
forces the cookie `Secure` flag, so production must use HTTPS. Provide a
random `SECRET_KEY` of at least 32 characters through the deployment
environment and set `APP_ENV=production`; never use Flask debug mode in
production.

## Verify authentication

Run the focused automated tests:

```bash
python -m unittest discover -s tests -v
```

The tests cover successful and failed login, generic credential errors,
inactive administrators, CSRF rejection, protected dashboard access, logout,
password hashing, and the interactive administrator-creation command.
