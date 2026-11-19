import re
import threading
from datetime import datetime, timezone
from queue import Empty, Full, Queue

import requests
import serial

PORT = (
    "/dev/serial/by-id/"
    "usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0"
)
API_URL = "http://127.0.0.1:5000/api/events"

haendelser = Queue(maxsize=100)
kommandoer = Queue(maxsize=10)
usb_klar = threading.Event()
status_laas = threading.Lock()
laag_vaerdi = None
sidste_aabning = None


def laes_laagstatus():
    with status_laas:
        return laag_vaerdi, sidste_aabning


def opdater_laagstatus(vaerdi):
    global laag_vaerdi, sidste_aabning
    with status_laas:
        if vaerdi == 1 and laag_vaerdi != 1:
            sidste_aabning = datetime.now(timezone.utc)
        laag_vaerdi = vaerdi


def send_bip(nummer):
    """Returnerer kun, hvis ESP32'en kvitterer for denne paamindelse."""
    if not usb_klar.is_set():
        raise ConnectionError("USB-forbindelsen til buzzeren er ikke klar")

    kvittering = threading.Event()
    try:
        kommandoer.put_nowait((nummer, kvittering))
    except Full:
        raise ConnectionError("USB-kommandokoen er fuld") from None

    if not kvittering.wait(timeout=6):
        raise TimeoutError(f"Ingen USB-kvittering for paamindelse {nummer}")


def send_haendelser(stop):
    data = None
    while not stop.is_set():
        if data is None:
            try:
                data = haendelser.get(timeout=0.5)
            except Empty:
                continue

        try:
            svar = requests.post(API_URL, json=data, timeout=5)
            svar.raise_for_status()
            print("Gemt:", data, flush=True)
            data = None
        except requests.RequestException as fejl:
            print("Sensorhaendelsen kunne ikke bekraeftes gemt:", data, fejl,
                  flush=True)
            stop.wait(2)

    if data is not None:
        print("Usendt sensorhaendelse ved stop:", data, flush=True)


def koer_sensorlaeser(stop):
    global laag_vaerdi
    sender_stop = threading.Event()
    sender = None

    try:
        # exclusive=True forhindrer endnu en laeser i at aabne porten paa Linux.
        with serial.Serial(PORT, 115200, timeout=0.2, exclusive=True) as forbindelse:
            sender = threading.Thread(
                target=send_haendelser, args=(sender_stop,), name="API-sender"
            )
            sender.start()
            usb_klar.set()
            venter_paa = None
            print("USB-sensorlaeser og buzzerstyring startet.", flush=True)

            while not stop.is_set():
                try:
                    nummer, kvittering = kommandoer.get_nowait()
                except Empty:
                    pass
                else:
                    venter_paa = (nummer, kvittering)
                    forbindelse.write(f"BIP:{nummer}\n".encode("utf-8"))
                    forbindelse.flush()

                besked = forbindelse.readline().decode(
                    "utf-8", errors="replace"
                ).strip()

                ack = re.fullmatch(r"ACK:(\d+)", besked)
                if ack and venter_paa is not None:
                    if int(ack.group(1)) == venter_paa[0]:
                        venter_paa[1].set()
                        venter_paa = None
                        print("Buzzer kvitterede:", besked, flush=True)

                resultat = re.fullmatch(r"Sensorværdi:\s*([01])", besked)
                if resultat:
                    opdater_laagstatus(int(resultat.group(1)))
                    data = {
                        "sensor_id": "REED-01",
                        "value": int(resultat.group(1)),
                    }
                    try:
                        haendelser.put_nowait(data)
                        print("Modtaget fra USB:", data, flush=True)
                    except Full:
                        print("Sensor-koen er fuld; haendelsen blev ikke gemt:",
                              data, flush=True)

    except (serial.SerialException, OSError) as fejl:
        print("USB-forbindelsesfejl:", fejl, flush=True)
    finally:
        usb_klar.clear()
        with status_laas:
            laag_vaerdi = None
        sender_stop.set()
        if sender is not None:
            sender.join()
        if not haendelser.empty():
            print("Sensorhaendelser tilbage i koen er ikke bekraeftet gemt.",
                  flush=True)


if __name__ == "__main__":
    print("Start app.py. Den starter nu USB-laeseren automatisk.")
