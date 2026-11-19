from getpass import getpass

import requests

username = input("Brugernavn til hjemmesiden: ")
password = getpass("Adgangskode til hjemmesiden: ")

svar = requests.post(
    "http://127.0.0.1:5000/api/login",
    json={"username": username, "password": password},
    timeout=5,
)

print("Login, HTTP-status:", svar.status_code)
data = svar.json()

if svar.status_code == 200:
    print("Token modtaget:", bool(data.get("access_token")))

    admin_svar = requests.get(
        "http://127.0.0.1:5000/api/admin/users",
        headers={
            "Authorization": "Bearer " + data["access_token"]
        },
        timeout=5,
    )

    print("Administratorfunktion, HTTP-status:", admin_svar.status_code)

    if admin_svar.status_code == 200:
        print(admin_svar.json())
    else:
        print(admin_svar.text)

else:
    print("Fejl:", data.get("error"))
if svar.status_code == 200:
    events_svar = requests.get(
        "http://127.0.0.1:5000/api/events",
        headers={"Authorization": "Bearer " + data["access_token"]},
        timeout=5,
    )

    print("Sensorhændelser, HTTP-status:", events_svar.status_code)

    if not events_svar.ok:
        print(events_svar.text)