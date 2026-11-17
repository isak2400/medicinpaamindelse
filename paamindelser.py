import logging

import psycopg
import requests


def koer_paamindelser(stop):
    while not stop.is_set():
        try:
            with psycopg.connect(
                host="localhost",
                dbname="medicinpaamindelse",
                user="medicin_app",
                connect_timeout=5,
            ) as forbindelse:
                paamindelse = forbindelse.execute(
                    """
                    SELECT id FROM reminders
                    WHERE scheduled_at <= CURRENT_TIMESTAMP
                      AND triggered = FALSE
                    ORDER BY scheduled_at, id
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                    """
                ).fetchone()

                if paamindelse is not None:
                    svar = requests.post(
                        "http://172.20.10.3:8080/bip",
                        timeout=5,
                    )
                    svar.raise_for_status()

                    forbindelse.execute(
                        "UPDATE reminders SET triggered = TRUE WHERE id = %s",
                        (paamindelse[0],),
                    )

            if paamindelse is not None:
                print(f"Påmindelse {paamindelse[0]} sendt til buzzeren")

        except (psycopg.Error, requests.RequestException):
            logging.exception("Påmindelsen kunne ikke gennemføres")

        stop.wait(2)