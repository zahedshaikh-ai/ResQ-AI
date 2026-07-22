import sys
import io

# Force UTF-8 output so emoji in print() calls don't raise
# UnicodeEncodeError on Windows consoles that default to cp1252.
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from flask import Flask
from config import Config

from routes.home import home_bp
from routes.weather import weather_bp
from routes.incident_routes import incident_bp
from routes.ai import ai_bp

app = Flask(__name__)

app.config.from_object(Config)

app.register_blueprint(home_bp)
app.register_blueprint(weather_bp)
app.register_blueprint(incident_bp)
app.register_blueprint(ai_bp, url_prefix="/api")

if __name__ == "__main__":
    print("\n========== REGISTERED ROUTES ==========")
    for rule in app.url_map.iter_rules():
        print(rule)
    print("=======================================\n")
    app.run(debug=True)
