import time

import requests

ESP_URL = "http://192.168.137.154:8080/afstand"
API_URL = "http://127.0.0.1:5000/api/events"


def main():
    sidst_gemte = None

    try:
        while True:
            try:
                svar = requests.get(ESP_URL, timeout=5)
                svar.raise_for_status()
                data = svar.json()

                if not isinstance(data, dict):
                    raise ValueError("Uventet svar fra ESP32")

                vaerdi = data.get("value")
                if type(vaerdi) is not int or vaerdi not in (0, 1):
                    print("Ingen gyldig afstandsmaaling; ingen haendelse gemt.",
                          flush=True)
                elif vaerdi != sidst_gemte:
                    haendelse = {"sensor_id": "AFSTAND-01", "value": vaerdi}
                    gemt = requests.post(API_URL, json=haendelse, timeout=5)
                    gemt.raise_for_status()
                    sidst_gemte = vaerdi
                    print("Gemt:", haendelse, "Afstand:",
                          data.get("distance_cm"), "cm", flush=True)

            except (requests.RequestException, ValueError) as fejl:
                print("Kunne ikke hente eller gemme afstandshaendelsen:",
                      fejl, flush=True)

            time.sleep(2)

    except KeyboardInterrupt:
        print("Afstandslaeser stoppet.", flush=True)


if __name__ == "__main__":
    main()
