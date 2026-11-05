"""Local JSON API for the screening model.

Run from the `python/` directory with `python3 -m chp.server`. The port defaults to 8401 and
can be changed with the CHP_PORT environment variable.
"""

import json
import math
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple
from urllib.parse import parse_qs, urlparse

from . import data
from .model import analyze

DEFAULT_PORT = 8401

ANALYZE_NUMBER_FIELDS = ("flowM3d", "codMgL", "vsMgL", "hrtDays", "tempC")
TECH_NUMBER_FIELDS = ("etaEl", "etaTh", "capexPerKw", "opexPerKwh")


class BadRequest(Exception):
    pass


def to_json_safe(value: Any) -> Any:
    """Replace infinities and NaN with None, because JSON.parse rejects them."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: to_json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json_safe(item) for item in value]
    return value


def _number(source: dict, key: str, where: str) -> float:
    value = source.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise BadRequest(f"{where}.{key} must be a finite number")
    return float(value)


def _choice(source: dict, key: str, allowed) -> str:
    value = source.get(key)
    if value not in allowed:
        raise BadRequest(f"{key} must be one of {', '.join(allowed)}")
    return value


STATE_IDS = tuple(row["id"] for row in data.STATE_ELECTRICITY_RATES)
STRENGTH_IDS = tuple(row["id"] for row in data.WASTEWATER_STRENGTHS)
TECH_NAMES = {tech["id"]: tech["name"] for tech in data.TECHNOLOGIES}


def config() -> dict:
    opening = data.presets(data.OPENING_STATE_ID, data.OPENING_PLANT_SIZE, data.OPENING_STRENGTH)
    return {
        "states": data.STATE_ELECTRICITY_RATES,
        "plantSizes": data.PLANT_SIZES,
        "wastewaterStrengths": data.WASTEWATER_STRENGTHS,
        "efficiencyBands": data.EFFICIENCY_BANDS,
        "costBands": data.COST_BANDS,
        "hrtBand": data.HRT_BAND,
        "olrBand": data.OLR_BAND,
        "hrtMinDays": data.HRT_MIN_DAYS,
        "methaneYieldAnchor": data.METHANE_YIELD_ANCHOR,
        "opening": {
            "stateId": data.OPENING_STATE_ID,
            "plantSize": data.OPENING_PLANT_SIZE,
            "strength": data.OPENING_STRENGTH,
            "feedstock": opening["feedstock"],
            "hrtDays": data.OPENING_HRT_DAYS,
            "tempC": data.OPENING_TEMP_C,
            "assumptions": data.default_assumptions(),
            "technologies": data.technologies_for_size(data.OPENING_PLANT_SIZE),
        },
    }


def presets(query: Dict[str, str]) -> dict:
    state_id = _choice(query, "state", STATE_IDS)
    size_id = _choice(query, "size", data.PLANT_SIZE_IDS)
    strength_id = _choice(query, "strength", STRENGTH_IDS)
    return data.presets(state_id, size_id, strength_id)


def run_analysis(body: Any) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("Request body must be a JSON object")
    state_id = _choice(body, "stateId", STATE_IDS)
    size_id = _choice(body, "plantSize", data.PLANT_SIZE_IDS)
    plant = {key: _number(body, key, "body") for key in ANALYZE_NUMBER_FIELDS}

    overrides = body.get("assumptions")
    if not isinstance(overrides, dict):
        raise BadRequest("assumptions must be an object")
    assumptions = data.default_assumptions()
    for key in assumptions:
        if key in overrides:
            assumptions[key] = _number(overrides, key, "assumptions")

    raw_techs = body.get("technologies")
    if not isinstance(raw_techs, list):
        raise BadRequest("technologies must be a list")
    technologies = []
    for index, raw in enumerate(raw_techs):
        if not isinstance(raw, dict) or raw.get("id") not in TECH_NAMES:
            raise BadRequest(f"technologies[{index}].id must be one of {', '.join(TECH_NAMES)}")
        if data.cost_band(raw["id"], size_id) is None:
            continue
        tech = {"id": raw["id"], "name": TECH_NAMES[raw["id"]]}
        for key in TECH_NUMBER_FIELDS:
            tech[key] = _number(raw, key, f"technologies[{index}]")
        technologies.append(tech)

    result = analyze(plant, assumptions, technologies, size_id)
    result["location"] = data.location(state_id, size_id)
    return result


def handle(method: str, raw_path: str, body: bytes = b"") -> Tuple[int, Any]:
    """Route a request and return (status, payload)."""
    url = urlparse(raw_path)
    query = {key: values[0] for key, values in parse_qs(url.query).items()}
    try:
        if method == "GET" and url.path == "/api/config":
            return 200, config()
        if method == "GET" and url.path == "/api/presets":
            return 200, presets(query)
        if method == "POST" and url.path == "/api/analyze":
            try:
                parsed = json.loads(body.decode("utf-8") or "null")
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise BadRequest("Request body is not valid JSON")
            return 200, run_analysis(parsed)
        return 404, {"error": f"No route for {method} {url.path}"}
    except BadRequest as error:
        return 400, {"error": str(error)}


class Handler(BaseHTTPRequestHandler):
    def _respond(self, method: str) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length > 0 else b""
        status, payload = handle(method, self.path, body)
        encoded = json.dumps(to_json_safe(payload), allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        self._respond("GET")

    def do_POST(self) -> None:
        self._respond("POST")

    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("CHP_LOG_REQUESTS"):
            super().log_message(format, *args)


def main() -> None:
    port = int(os.environ.get("CHP_PORT", DEFAULT_PORT))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"CHP model API listening on http://127.0.0.1:{port}", file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
