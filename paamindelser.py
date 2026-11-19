import logging
from datetime import datetime, timezone

import psycopg
import requests

from sensor_reader import send_bip, laes_laagstatus

MOTOR_BASE_URL = "http://192.168.137.154:8080"


def database():
    return psycopg.connect(
        host="localhost",
        dbname="medicinpaamindelse",
        user="medicin_app",
        connect_timeout=5,
    )


def stop_motor():
    svar = requests.post(MOTOR_BASE_URL + "/stop", timeout=3)
    svar.raise_for_status()
    if svar.text.strip() != "Motor stoppet":
        raise ValueError("Motoren bekraeftede ikke stopkommandoen")


def afslut_alarmer(aabningstid):
    with database() as forbindelse:
        forbindelse.execute(
            """
            UPDATE reminders SET alarm_finished = TRUE
            WHERE scheduled_at <= %s AND alarm_finished = FALSE
            """,
            (aabningstid,),
        )


def behandl_enhed(enhed):
    with database() as forbindelse:
        paamindelse = forbindelse.execute(
            """
            SELECT id, buzzer_sent, motor_sent FROM reminders
            WHERE scheduled_at <= CURRENT_TIMESTAMP
              AND alarm_finished = FALSE
            ORDER BY scheduled_at, id
            LIMIT 1
            FOR UPDATE SKIP LOCKED
            """
        ).fetchone()

        if paamindelse is None or laes_laagstatus()[0] != 0:
            return

        nummer, buzzer_sendt, motor_sendt = paamindelse
        allerede_sendt = buzzer_sendt if enhed == "buzzer" else motor_sendt

        if enhed == "buzzer":
            # Samme nummer starter ikke et nyt bipforloeb paa ESP32 nr. 1.
            send_bip(nummer)
        else:
            # Forlaenger vibrationsalarmen uden at nulstille pulserne.
            svar = requests.post(MOTOR_BASE_URL + "/vibrer", timeout=3)
            svar.raise_for_status()
            if svar.text.strip() != "Motor OK":
                raise ValueError("Motoren gav ikke den forventede kvittering")

        forbindelse.execute(
            """
            UPDATE reminders
            SET buzzer_sent = buzzer_sent OR %s,
                motor_sent = motor_sent OR %s
            WHERE id = %s
            """,
            (enhed == "buzzer", enhed == "motor", nummer),
        )
        forbindelse.execute(
            """
            UPDATE reminders
            SET triggered = buzzer_sent AND motor_sent
            WHERE id = %s
            """,
            (nummer,),
        )

    if not allerede_sendt:
        print(f"Paamindelse {nummer}: {enhed} bekraeftet", flush=True)


def koer_paamindelser(stop):
    behandlet_aabning = None
    stop_mangler = True
    fejltyper = (psycopg.Error, requests.RequestException,
                ConnectionError, TimeoutError, ValueError)
    try:
        while not stop.is_set():
            vaerdi, aabningstid = laes_laagstatus()
            try:
                if aabningstid is not None and aabningstid != behandlet_aabning:
                    afslut_alarmer(aabningstid)
                    behandlet_aabning = aabningstid
                    stop_mangler = True

                if vaerdi == 1:
                    # En allerede aaben boks starter ikke nye forfaldne alarmer.
                    afslut_alarmer(datetime.now(timezone.utc))

                if vaerdi is None:
                    stop_mangler = True

            except fejltyper as fejl:
                logging.warning("Alarmstatus kunne ikke gemmes: %s", fejl)
                stop_mangler = True
                stop.wait(2)
                continue

            if stop_mangler:
                try:
                    stop_motor()
                    stop_mangler = False
                except fejltyper as fejl:
                    logging.warning("Motorstop kunne ikke bekraeftes: %s", fejl)

            if vaerdi == 0:
                for enhed in ("buzzer", "motor"):
                    if stop.is_set():
                        break
                    if enhed == "motor" and stop_mangler:
                        continue
                    try:
                        behandl_enhed(enhed)
                    except fejltyper as fejl:
                        logging.warning("%s kunne ikke bekraeftes: %s", enhed, fejl)

            stop.wait(2)
    finally:
        try:
            stop_motor()
        except (requests.RequestException, ValueError) as fejl:
            logging.warning("Motorstop ved programlukning fejlede: %s", fejl)
