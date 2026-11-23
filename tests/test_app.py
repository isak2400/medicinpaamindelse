import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from werkzeug.security import generate_password_hash

TOKEN = "dummy-token-kun-til-tests"
HEADERS = {"Authorization": "Bearer " + TOKEN}


@pytest.mark.parametrize("sensor_id", ["REED 01", "REED/01", "A" * 31, ""])
def test_regex_afviser_ugyldigt_sensor_id(klient, sensor_id):
    svar = klient.post("/api/events", json={"sensor_id": sensor_id, "value": 0})
    assert svar.status_code == 400
    assert svar.json["error"] == "Ugyldigt sensor-ID"


@pytest.mark.parametrize("vaerdi", [-1, 2, "1", True, None])
def test_sensorvaerdi_skal_vaere_heltallet_nul_eller_et(klient, vaerdi):
    svar = klient.post("/api/events", json={"sensor_id": "REED-01", "value": vaerdi})
    assert svar.status_code == 400


def test_sensorhaendelse_skal_vaere_json(klient):
    svar = klient.post("/api/events", data="ikke JSON", content_type="text/plain")
    assert svar.status_code == 400


@pytest.mark.parametrize("vaerdi", [0, 1])
def test_gyldig_sensorhaendelse_gemmes(klient, falsk_db, vaerdi):
    falsk_db.execute.return_value.fetchone.return_value = (7,)
    svar = klient.post("/api/events", json={"sensor_id": "REED-01", "value": vaerdi})
    assert svar.status_code == 201
    assert svar.json == {"id": 7, "status": "gemt"}
    assert falsk_db.execute.call_args.args[1] == ("REED-01", vaerdi)


@pytest.mark.parametrize("sti", ["/api/events", "/api/admin/users"])
def test_beskyttet_get_afviser_manglende_token(klient, sti):
    assert klient.get(sti).status_code == 401


def test_paamindelse_kraever_token(klient):
    assert klient.post("/api/reminders", json={}).status_code == 401


def test_gyldigt_bearer_token_giver_sensorhaendelser(klient, falsk_db):
    falsk_db.execute.return_value.fetchone.return_value = (1,)
    tidspunkt = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    falsk_db.execute.return_value.fetchall.return_value = [(7, "REED-01", 0, tidspunkt)]

    svar = klient.get("/api/events", headers=HEADERS)
    assert svar.status_code == 200
    assert svar.json[0]["sensor_id"] == "REED-01"
    assert svar.json[0]["value"] == 0
    # Databasen skal modtage tokenets hash, ikke det raa token.
    token_hash = hashlib.sha256(TOKEN.encode()).hexdigest()
    assert falsk_db.execute.call_args_list[0].args[1] == (token_hash,)


def test_ukendt_eller_udloebet_token_afvises(klient, falsk_db):
    falsk_db.execute.return_value.fetchone.return_value = None
    svar = klient.get("/api/events", headers=HEADERS)
    assert svar.status_code == 401
    assert "ugyldigt eller udløbet" in svar.json["error"]


def test_login_kraever_adgangskode(klient):
    svar = klient.post("/api/login", json={"username": "testbruger"})
    assert svar.status_code == 400


def test_forkert_adgangskode_udsteder_ikke_token(klient, falsk_db):
    falsk_db.execute.return_value.fetchone.return_value = (
        1, generate_password_hash("korrekt-testkode")
    )
    svar = klient.post("/api/login", json={
        "username": "testbruger", "password": "forkert-testkode"
    })
    assert svar.status_code == 401
    assert "access_token" not in svar.json
    assert falsk_db.execute.call_count == 1


def test_korrekt_login_udsteder_token_og_gemmer_hash(klient, falsk_db):
    falsk_db.execute.return_value.fetchone.return_value = (
        1, generate_password_hash("korrekt-testkode")
    )
    svar = klient.post("/api/login", json={
        "username": "testbruger", "password": "korrekt-testkode"
    })
    assert svar.status_code == 200
    assert svar.json["token_type"] == "Bearer"
    assert svar.json["expires_in"] == 3600
    token = svar.json["access_token"]
    assert token
    gemt_hash = falsk_db.execute.call_args_list[1].args[1][0]
    assert gemt_hash == hashlib.sha256(token.encode()).hexdigest()
    assert gemt_hash != token


def test_hjemmepleje_maa_ikke_se_administratorens_brugerliste(klient, falsk_db):
    falsk_db.execute.return_value.fetchone.return_value = ("hjemmepleje",)
    svar = klient.get("/api/admin/users", headers=HEADERS)
    assert svar.status_code == 403
    assert falsk_db.execute.call_count == 1


def test_administrator_maa_se_brugerliste(klient, falsk_db):
    falsk_db.execute.return_value.fetchone.return_value = ("administrator",)
    falsk_db.execute.return_value.fetchall.return_value = [
        (1, "testadmin", "administrator")
    ]
    svar = klient.get("/api/admin/users", headers=HEADERS)
    assert svar.status_code == 200
    assert svar.json == [{"id": 1, "username": "testadmin", "role": "administrator"}]


@pytest.mark.parametrize("tidspunkt", [
    "ikke-et-tidspunkt",
    "2030-01-01T12:00:00",  # Mangler tidszone.
    "2000-01-01T12:00:00+00:00",  # Fortid.
])
def test_ugyldigt_paamindelsestidspunkt_afvises(klient, tidspunkt):
    svar = klient.post("/api/reminders", headers=HEADERS,
                       json={"scheduled_at": tidspunkt})
    assert svar.status_code == 400


def test_fremtidig_paamindelse_med_tidszone_accepteres(klient, falsk_db):
    falsk_db.execute.return_value.fetchone.side_effect = [(1,), (9,)]
    tidspunkt = datetime.now(timezone.utc) + timedelta(days=1)
    svar = klient.post("/api/reminders", headers=HEADERS,
                       json={"scheduled_at": tidspunkt.isoformat()})
    assert svar.status_code == 201
    assert svar.json["id"] == 9
    assert svar.json["status"] == "planlagt"
