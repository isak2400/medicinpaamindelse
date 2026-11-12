import re

import psycopg
from flask import Flask, jsonify, request, render_template

app = Flask(__name__)


@app.get("/")
def forside():
    return render_template("index.html")


@app.post("/api/events")
def gem_sensorhaendelse():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Send data som JSON"), 400

    sensor_id = data.get("sensor_id")
    value = data.get("value")

    if not isinstance(sensor_id, str):
        return jsonify(error="Sensor-ID mangler"), 400

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,30}", sensor_id):
        return jsonify(error="Ugyldigt sensor-ID"), 400

    if type(value) is not int or value not in (0, 1):
        return jsonify(error="Værdien skal være 0 eller 1"), 400

    try:
        with psycopg.connect(
            host="localhost",
            dbname="medicinpaamindelse",
            user="medicin_app",
            connect_timeout=5,
        ) as forbindelse:
            resultat = forbindelse.execute(
                """
                INSERT INTO sensor_events (sensor_id, value)
                VALUES (%s, %s)
                RETURNING id
                """,
                (sensor_id, value),
            ).fetchone()

    except psycopg.Error:
        app.logger.exception("Databasefejl")
        return jsonify(error="Hændelsen kunne ikke gemmes"), 503

    return jsonify(id=resultat[0], status="gemt"), 201
@app.get("/api/events")
def hent_sensorhaendelser():
    try:
        with psycopg.connect(
            host="localhost",
            dbname="medicinpaamindelse",
            user="medicin_app",
            connect_timeout=5,
        ) as forbindelse:
            raekker = forbindelse.execute(
                """
                SELECT id, sensor_id, value, received_at
                FROM sensor_events
                ORDER BY id DESC
                LIMIT 20
                """
            ).fetchall()

    except psycopg.Error:
        app.logger.exception("Databasefejl")
        return jsonify(error="Hændelserne kunne ikke hentes"), 503

    return jsonify([
        {
            "id": raekke[0],
            "sensor_id": raekke[1],
            "value": raekke[2],
            "received_at": raekke[3].isoformat(),
        }
        for raekke in raekker
    ])

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
