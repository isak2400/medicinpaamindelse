import re
import hashlib
import secrets
from sensor_reader import koer_sensorlaeser
from threading import Event, Thread
from paamindelser import koer_paamindelser
from datetime import datetime, timedelta, timezone

from werkzeug.security import check_password_hash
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
    med_opsummering = request.args.get("opsummering") == "1"
    authorization = request.headers.get("Authorization", "").split()

    if len(authorization) != 2 or authorization[0].lower() != "bearer":
        return jsonify(error="Bearer Token mangler"), 401

    token_hash = hashlib.sha256(
        authorization[1].encode("utf-8")
    ).hexdigest()

    try:
        with psycopg.connect(
            host="localhost",
            dbname="medicinpaamindelse",
            user="medicin_app",
            connect_timeout=5,
        ) as forbindelse:
            gyldigt_token = forbindelse.execute(
                """
                SELECT user_id
                FROM access_tokens
                WHERE token_hash = %s
                  AND expires_at > CURRENT_TIMESTAMP
                """,
                (token_hash,),
            ).fetchone()

            if gyldigt_token is None:
                return jsonify(error="Token er ugyldigt eller udløbet"), 401

            raekker = forbindelse.execute(
                """
                SELECT id, sensor_id, value, received_at
                FROM sensor_events
                ORDER BY id DESC
                LIMIT 20
                """
            ).fetchall()

            if med_opsummering:
                opsummering = forbindelse.execute(
                    """
                    SELECT sensor_id, COUNT(*) AS antal_haendelser
                    FROM sensor_events
                    GROUP BY sensor_id
                    HAVING COUNT(*) >= 2
                    ORDER BY antal_haendelser DESC, sensor_id
                    """
                ).fetchall()

    except psycopg.Error:
        app.logger.exception("Databasefejl")
        return jsonify(error="Hændelserne kunne ikke hentes"), 503

    haendelser = [
        {
            "id": raekke[0],
            "sensor_id": raekke[1],
            "value": raekke[2],
            "received_at": raekke[3].isoformat(),
        }
        for raekke in raekker
    ]

    if med_opsummering:
        return jsonify(
            haendelser=haendelser,
            sensoropsummering=[
                {"sensor_id": sensor_id, "antal_haendelser": antal}
                for sensor_id, antal in opsummering
            ],
        )

    return jsonify(haendelser)
@app.post("/api/login")
def login():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Send login som JSON"), 400

    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify(error="Brugernavn og adgangskode mangler"), 400

    try:
        with psycopg.connect(
            host="localhost",
            dbname="medicinpaamindelse",
            user="medicin_app",
            connect_timeout=5,
        ) as forbindelse:
            bruger = forbindelse.execute(
                "SELECT id, password_hash FROM users WHERE username = %s",
                (username,),
            ).fetchone()

            if bruger is None:
                return jsonify(error="Forkert brugernavn eller adgangskode"), 401

            if not check_password_hash(bruger[1], password):
                return jsonify(error="Forkert brugernavn eller adgangskode"), 401

            token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
            expires_at = datetime.now(timezone.utc) + timedelta(hours=1)

            forbindelse.execute(
                """
                INSERT INTO access_tokens (token_hash, user_id, expires_at)
                VALUES (%s, %s, %s)
                """,
                (token_hash, bruger[0], expires_at),
            )

    except psycopg.Error:
        app.logger.exception("Databasefejl ved login")
        return jsonify(error="Login kunne ikke gennemføres"), 503

    svar = jsonify(
        access_token=token,
        token_type="Bearer",
        expires_in=3600,
    )
    svar.headers["Cache-Control"] = "no-store"
    return svar
@app.get("/api/admin/users")
def vis_brugere():
    authorization = request.headers.get("Authorization", "").split()

    if len(authorization) != 2 or authorization[0].lower() != "bearer":
        return jsonify(error="Bearer Token mangler"), 401

    token_hash = hashlib.sha256(
        authorization[1].encode("utf-8")
    ).hexdigest()

    try:
        with psycopg.connect(
            host="localhost",
            dbname="medicinpaamindelse",
            user="medicin_app",
            connect_timeout=5,
        ) as forbindelse:
            bruger = forbindelse.execute(
                """
                SELECT users.role
                FROM access_tokens
                JOIN users ON users.id = access_tokens.user_id
                WHERE access_tokens.token_hash = %s
                  AND access_tokens.expires_at > CURRENT_TIMESTAMP
                """,
                (token_hash,),
            ).fetchone()

            if bruger is None:
                return jsonify(error="Token er ugyldigt eller udløbet"), 401

            if bruger[0] != "administrator":
                return jsonify(error="Kun administrator har adgang"), 403

            brugere = forbindelse.execute(
                "SELECT id, username, role FROM users ORDER BY id"
            ).fetchall()

    except psycopg.Error:
        app.logger.exception("Databasefejl")
        return jsonify(error="Brugerne kunne ikke hentes"), 503

    return jsonify([
        {
            "id": bruger[0],
            "username": bruger[1],
            "role": bruger[2],
        }
        for bruger in brugere
    ])
@app.post("/api/reminders")
def opret_paamindelse():
    authorization = request.headers.get("Authorization", "").split()

    if len(authorization) != 2 or authorization[0].lower() != "bearer":
        return jsonify(error="Bearer Token mangler"), 401

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Send data som JSON"), 400

    tidspunkt_tekst = data.get("scheduled_at")

    if not isinstance(tidspunkt_tekst, str):
        return jsonify(error="Medicinens tidspunkt mangler"), 400

    try:
        tidspunkt = datetime.fromisoformat(tidspunkt_tekst)
    except ValueError:
        return jsonify(error="Ugyldigt tidspunkt"), 400

    if tidspunkt.tzinfo is None:
        return jsonify(error="Tidspunktet skal indeholde tidszone"), 400

    if tidspunkt <= datetime.now(timezone.utc):
        return jsonify(error="Vælg et tidspunkt i fremtiden"), 400

    token_hash = hashlib.sha256(
        authorization[1].encode("utf-8")
    ).hexdigest()

    try:
        with psycopg.connect(
            host="localhost",
            dbname="medicinpaamindelse",
            user="medicin_app",
            connect_timeout=5,
        ) as forbindelse:
            bruger = forbindelse.execute(
                """
                SELECT user_id
                FROM access_tokens
                WHERE token_hash = %s
                  AND expires_at > CURRENT_TIMESTAMP
                """,
                (token_hash,),
            ).fetchone()

            if bruger is None:
                return jsonify(error="Token er ugyldigt eller udløbet"), 401

            paamindelse = forbindelse.execute(
                """
                INSERT INTO reminders (scheduled_at, created_by)
                VALUES (%s, %s)
                RETURNING id
                """,
                (tidspunkt, bruger[0]),
            ).fetchone()

    except psycopg.Error:
        app.logger.exception("Databasefejl ved oprettelse af påmindelse")
        return jsonify(error="Påmindelsen kunne ikke gemmes"), 503

    return jsonify(
        id=paamindelse[0],
        scheduled_at=tidspunkt.isoformat(),
        status="planlagt",
    ), 201
if __name__ == "__main__":
    stop = Event()

    usb_traad = Thread(
        target=koer_sensorlaeser,
        args=(stop,),
        name="USB",
    )
    traad = Thread(
        target=koer_paamindelser,
        args=(stop,),
        name="Paamindelser",
    )

    usb_traad.start()
    traad.start()

    try:
        app.run(
            host="127.0.0.1",
            port=5000,
            debug=False,
            use_reloader=False,
        )
    finally:
        stop.set()
        usb_traad.join()
        traad.join()
