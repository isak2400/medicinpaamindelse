from getpass import getpass

import psycopg
from werkzeug.security import generate_password_hash

database_password = getpass("Adgangskode til medicin_app: ")
username = input("Nyt brugernavn til hjemmesiden: ").strip()
password = getpass("Ny adgangskode til hjemmesiden: ")
confirmation = getpass("Gentag den nye adgangskode: ")

if not username or len(username) > 50:
    raise SystemExit("Brugernavnet skal være mellem 1 og 50 tegn.")

if len(password) < 3:
    raise SystemExit("Brug mindst 3 tegn i adgangskoden.")

if password != confirmation:
    raise SystemExit("Adgangskoderne er ikke ens.")

password_hash = generate_password_hash(password)

try:
    with psycopg.connect(
        host="localhost",
        dbname="medicinpaamindelse",
        user="medicin_app",
        password=database_password,
        connect_timeout=5,
    ) as forbindelse:
        forbindelse.execute(
            "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
            (username, password_hash),
        )

    print("Brugeren er oprettet.")

except psycopg.errors.UniqueViolation:
    print("Brugernavnet findes allerede.")