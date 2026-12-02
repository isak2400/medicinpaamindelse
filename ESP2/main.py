import network
import socket
import select
import json
from machine import Pin, time_pulse_us
from time import sleep, sleep_us, ticks_ms, ticks_diff

trig = Pin(26, Pin.OUT, value=0)
echo = Pin(25, Pin.IN)
motor = Pin(33, Pin.OUT, value=0)

wifi = network.WLAN(network.STA_IF)
wifi.active(False)
sleep(1)
wifi.active(True)
sleep(1)
wifi.connect("Mak", "future00")

for forsog in range(30):
    if wifi.isconnected():
        break
    sleep(1)

if not wifi.isconnected():
    raise RuntimeError("Wi-Fi-forbindelsen mislykkedes")

wifi.ifconfig(("192.168.137.26", "255.255.255.0", "192.168.137.1", "192.168.137.1"))
print("IP-adresse:", wifi.ifconfig()[0])


def maal_afstand():
    trig.off()
    sleep_us(2)
    trig.on()
    sleep_us(10)
    trig.off()
    try:
        varighed = time_pulse_us(echo, 1, 30000)
        if varighed >= 0:
            return round(varighed * 0.0343 / 2, 1)
    except OSError:
        pass
    return None


def send_svar(forbindelse, status, data, indholdstype="text/plain"):
    indhold = data.encode()
    header = (
        "HTTP/1.1 " + status + "\r\n"
        "Content-Type: " + indholdstype + "\r\n"
        "Content-Length: " + str(len(indhold)) + "\r\n"
        "Connection: close\r\n\r\n"
    ).encode()
    forbindelse.write(header + indhold)


server = socket.socket()
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("0.0.0.0", 8080))
server.listen(1)
vent = select.poll()
vent.register(server, select.POLLIN)

afstand = None
sidste_maaling = ticks_ms()
alarm_aktiv = False
motor_taendt = False
sidste_skift = ticks_ms()
sidste_forlaengelse = ticks_ms()

print("Venter paa besked fra Pi...")

try:
    while True:
        nu = ticks_ms()

        # Pi'en forlaenger alarmen loebende. Uden kontakt stopper den efter 10 sek.
        if alarm_aktiv and ticks_diff(nu, sidste_forlaengelse) >= 10000:
            alarm_aktiv = False
            motor_taendt = False
            motor.off()
            print("Motor stoppet: ingen forlaengelse fra Pi")

        if alarm_aktiv:
            interval = 300 if motor_taendt else 700
            if ticks_diff(nu, sidste_skift) >= interval:
                motor_taendt = not motor_taendt
                motor.value(1 if motor_taendt else 0)
                sidste_skift = nu

        if ticks_diff(nu, sidste_maaling) >= 1000:
            afstand = maal_afstand()
            print("Afstand:", afstand, "cm")
            sidste_maaling = ticks_ms()

        if not vent.poll(50):
            continue

        forbindelse, adresse = server.accept()
        forbindelse.settimeout(0.5)
        try:
            besked = forbindelse.readline()
            while True:
                header = forbindelse.readline()
                if header in (b"\r\n", b"\n", b""):
                    break

            if besked.startswith(b"POST /vibrer "):
                if not alarm_aktiv:
                    motor_taendt = True
                    motor.on()
                    sidste_skift = ticks_ms()
                    print("Vibrationsalarm startet")
                alarm_aktiv = True
                sidste_forlaengelse = ticks_ms()
                send_svar(forbindelse, "200 OK", "Motor OK")

            elif besked.startswith(b"POST /stop "):
                alarm_aktiv = False
                motor_taendt = False
                motor.off()
                send_svar(forbindelse, "200 OK", "Motor stoppet")
                print("Vibrationsalarm stoppet")

            elif besked.startswith(b"GET /afstand "):
                tilstand = None if afstand is None else int(afstand >= 30)
                data = json.dumps({
                    "sensor_id": "AFSTAND-01",
                    "value": tilstand,
                    "distance_cm": afstand,
                    "motor_alarm": alarm_aktiv,
                })
                send_svar(forbindelse, "200 OK", data, "application/json")

            else:
                send_svar(forbindelse, "404 Not Found", "")

        except OSError as fejl:
            motor.off()
            motor_taendt = False
            sidste_skift = ticks_ms()
            print("Forbindelsesfejl:", fejl)
        finally:
            forbindelse.close()

finally:
    motor.off()
    server.close()
