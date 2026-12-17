from dotenv import load_dotenv

load_dotenv()

from app import create_app
from app.services.census import ensure_census_loaded

app = create_app()


if __name__ == "__main__":
    app.logger.setLevel("INFO")
    ensure_census_loaded(app)
    app.run(
        host="127.0.0.1",
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
