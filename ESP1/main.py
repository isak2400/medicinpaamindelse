import sys
import select
from machine import Pin, PWM
from time import sleep, ticks_ms, ticks_diff

sensor = Pin(27, Pin.IN, Pin.PULL_UP)
buzzer = PWM(Pin(25), freq=4000, duty_u16=0)

indgang = select.poll()
indgang.register(sys.stdin, select.POLLIN)

sidste_vaerdi = sensor.value()
sidste_alarm = None
alarm_aktiv = False
bip_taendt = False
sidste_skift = ticks_ms()

print("Sensorværdi:", sidste_vaerdi)

try:
    while True:
        vaerdi = sensor.value()

        if vaerdi != sidste_vaerdi:
            sleep(0.05)

            if sensor.value() == vaerdi:
                sidste_vaerdi = vaerdi
                print("Sensorværdi:", vaerdi)

                if vaerdi == 1:
                    alarm_aktiv = False
                    bip_taendt = False
                    buzzer.duty_u16(0)
                    print("Alarm stoppet: låg åbnet")

        if indgang.poll(20):
            kommando = sys.stdin.readline().strip()

            if kommando.startswith("BIP:"):
                nummer = kommando[4:]

                if nummer.isdigit():
                    if nummer != sidste_alarm:
                        sidste_alarm = nummer
                        alarm_aktiv = sidste_vaerdi == 0
                        bip_taendt = alarm_aktiv
                        buzzer.duty_u16(32768 if bip_taendt else 0)
                        sidste_skift = ticks_ms()

                        if alarm_aktiv:
                            print("Alarm startet:", nummer)
                        else:
                            print("Låget er allerede åbent; alarm starter ikke")

                    # Kvitterer for modtaget kommando, ikke medicinindtag.
                    print("ACK:" + nummer)

        if alarm_aktiv and ticks_diff(ticks_ms(), sidste_skift) >= 500:
            bip_taendt = not bip_taendt
            buzzer.duty_u16(32768 if bip_taendt else 0)
            sidste_skift = ticks_ms()

finally:
    buzzer.duty_u16(0)
    buzzer.deinit()
