from __future__ import annotations

import logging
import os

import requests
from flask import Flask, Response, jsonify, request, send_from_directory

from server.config import Settings
from server.routes import api
from server.services.assistant import Asistente
from server.services.catalog import Catalogo
from server.services.limits import Freno
from server.services.llm import Modelos
from server.services.seasons import Temporadas

# cloudflareinsights: la analítica sin cookies que Cloudflare añade a la página
CSP = "default-src 'self'; script-src 'self' https://static.cloudflareinsights.com; img-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self' https://cloudflareinsights.com; font-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"


def create_app() -> Flask:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    s = Settings.from_env()
    app = Flask(__name__, static_folder=None)
    app.config.update(PORT=s.port, MAX_CONTENT_LENGTH=96 * 1024)
    app.json.sort_keys = False

    modelos = Modelos(s)
    catalogo = Catalogo(s, modelos.vectorizar if s.cf_token else None)
    temporadas = Temporadas(s, catalogo)
    app.extensions |= {"catalogo": catalogo, "modelos": modelos, "asistente": Asistente(s, catalogo, modelos, temporadas), "freno": Freno(s.per_minute, s.per_day)}
    catalogo.vigilar()
    temporadas.vigilar()
    app.register_blueprint(api, url_prefix="/api")

    @app.get("/img/<clase>/<item_id>-<etiqueta>.webp")
    def imagen(clase: str, item_id: str, etiqueta: str):
        try:
            datos = catalogo.imagen(clase, item_id, etiqueta)
        except requests.RequestException:
            return jsonify({"error": "Sin imagen ahora mismo"}), 502, {"Cache-Control": "no-store"}
        if not datos:
            return jsonify({"error": "No existe"}), 404, {"Cache-Control": "public, max-age=300"}
        return Response(datos, mimetype="image/webp", headers={"Cache-Control": "public, max-age=31536000, immutable"})

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def web(path: str):
        if path.startswith("api/"):
            return jsonify({"error": "No existe"}), 404
        if path and (s.dist_dir / path).is_file():
            r = send_from_directory(s.dist_dir, path)
            r.headers["Cache-Control"] = "public, max-age=31536000, immutable" if path.startswith(("assets/", "fonts/")) else "public, max-age=86400"
            return r
        if path.startswith(("assets/", "fonts/")) or "." in path.rsplit("/", 1)[-1]:
            return jsonify({"error": "No existe"}), 404, {"Cache-Control": "no-store"}      # que un fichero que aún no está no se quede en ninguna caché
        r = send_from_directory(s.dist_dir, "index.html")
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.after_request
    def cabeceras(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if not request.path.startswith("/api/"):
            r.headers.setdefault("Content-Security-Policy", CSP)
        return r

    return app
