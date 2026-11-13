import re
import threading
from queue import Empty, Full, Queue

import requests
import serial

PORT = (
    "/dev/serial/by-id/"
    "usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0"
)

API_URL = "http://127.0.0.1:5000/api/events"

haendelser = Queue(maxsize=100)
stop_signal = threading.Event()


def send_haendelser():
    while not stop_signal.is_set():
        try:
            data = haendelser.get(timeout=1)
        except Empty:
            continue

        try:
            svar = requests.post(API_URL, json=data, timeout=5)
            svar.raise_for_status()
            print("Gemt:", data, flush=True)

        except requests.RequestException as fejl:
            print(
                "Hændelsen kunne ikke bekræftes gemt:",
                data,
                fejl,
                flush=True,
            )


def main():
    try:
        with serial.Serial(PORT, 115200, timeout=1) as forbindelse:
            sender = threading.Thread(
                target=send_haendelser,
                name="API-sender",
            )
            sender.start()

            print("USB-læser og API-sender er startet.", flush=True)

            try:
                while True:
                    besked = forbindelse.readline().decode(
                        "utf-8", errors="replace"
                    ).strip()

                    resultat = re.fullmatch(
                        r"Sensorværdi:\s*([01])", besked
                    )

                    if resultat:
                        data = {
                            "sensor_id": "REED-01",
                            "value": int(resultat.group(1)),
                        }

                        try:
                            haendelser.put_nowait(data)
                            print("Modtaget fra USB:", data, flush=True)
                        except Full:
                            print(
                                "Køen er fuld. Hændelsen blev ikke gemt:",
                                data,
                                flush=True,
                            )

            except KeyboardInterrupt:
                print("\nStopper programmet...", flush=True)

            finally:
                stop_signal.set()
                sender.join()

                if not haendelser.empty():
                    print(
                        "Hændelser tilbage i køen blev ikke sendt.",
                        flush=True,
                    )

    except serial.SerialException as fejl:
        print("USB-forbindelsesfejl:", fejl, flush=True)


if __name__ == "__main__":
    main()