import re

import requests
import serial

PORT = (
    "/dev/serial/by-id/"
    "usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0"
)

API_URL = "http://127.0.0.1:5000/api/events"

try:
    with serial.Serial(PORT, 115200, timeout=1) as forbindelse:
        print("Lytter efter sensorbeskeder.", flush=True)

        while True:
            besked = forbindelse.readline().decode(
                "utf-8", errors="replace"
            ).strip()

            resultat = re.fullmatch(r"Sensorværdi:\s*([01])", besked)

            if resultat:
                data = {
                    "sensor_id": "REED-01",
                    "value": int(resultat.group(1)),
                }

                try:
                    svar = requests.post(
                        API_URL,
                        json=data,
                        timeout=5,
                    )
                    svar.raise_for_status()
                    print("Gemt:", data, flush=True)

                except requests.RequestException as fejl:
                    print("Kunne ikke sende hændelsen:", fejl, flush=True)

except KeyboardInterrupt:
    print("\nProgrammet er stoppet.")
except serial.SerialException as fejl:
    print("USB-forbindelsesfejl:", fejl)
