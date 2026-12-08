# Greenhouse Monitor

A reconstructed greenhouse monitoring project with Arduino firmware, a Flask and SQLite telemetry service, and a dashboard. The supplied server projects established the temperature, humidity, soil moisture, pump and fan fields. The ESP32, SHT20, analog soil probe and Wi-Fi transport are choices for this reconstruction. The original Railway notes described cellular/GPRS transport.

## Preview without hardware

With Python 3.9 or later, from the project directory:

```sh
python -m venv .venv
# Windows PowerShell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

On macOS or Linux, substitute `.venv/bin/python`. Open **http://127.0.0.1:5050**. Demo mode shows labeled simulated readings and alerts. Live device mode displays stored device readings, output states and stale-data status. The demo does not insert rows into the live database.

## Connect a device

1. Follow the [wiring reference](hardware/wiring.md). Open [GreenhouseMonitor.ino](firmware/GreenhouseMonitor/GreenhouseMonitor.ino) in Arduino IDE. Select **ESP32 Dev Module** from the Espressif ESP32 Arduino core. The sketch uses the core's Wi-Fi, HTTP and Wire libraries.
2. Copy `secrets.example.h` to `secrets.h`. Set the Wi-Fi details, the telemetry URL, and a strong shared API key. Use a URL ending in `/data`. For HTTPS, supply a trusted PEM root CA. Plain HTTP is intended for a trusted local network.
3. Set `GREENHOUSE_API_KEY` to the same value on the server. Set `GREENHOUSE_HOST=0.0.0.0` to receive LAN traffic and use the computer's LAN address in the sketch. By default the server binds to loopback and device ingestion is disabled. Readings are visible to users who can reach the dashboard. Use an authenticated HTTPS gateway before exposing the service outside a private network.
4. Verify the readings at 115200 baud and calibrate `DryRaw` and `WetRaw` for the installed soil sensor. Output control is disabled by default. Verify the driver circuits and switch `EnableActuators` on for a supervised bench test.

The firmware raises a local alarm for hot or dry readings and for detected sensor faults. In actuator mode, the fan turns on at 32 °C and off at 30 °C. Dry soil triggers a short pump pulse with a cooldown. The dry condition clears at 40% soil moisture. Outputs turn off on detected sensor faults. The dashboard uses the raw alert thresholds (32 °C and 30%) and reports the most recently received output state. The sensor node makes its own control decisions when Wi-Fi is down.

## Telemetry

`POST /data` accepts JSON with an `X-API-Key` header. The server records its UTC receipt time. The `soil` and `hum` fields are percentages, and `temp` is in °C.

```json
{"temp": 31.7, "hum": 63.5, "soil": 32.1, "pump": 0, "fan": 1}
```

`GET /api/readings?mode=live` returns the latest window of recorded data. `GET /health` checks the HTTP service. Use `GREENHOUSE_DB` to select a persistent SQLite path. The reconstructed API uses POST with a header key. Update clients that previously sent a key in a query string.

## Hardware scope

The [wiring reference](hardware/wiring.md), [editable wiring diagram](hardware/wiring.drawio), and [connection list](hardware/connections.csv) describe the reconstructed circuit. No original Altium source was available. Board fabrication and live sensor and actuator behavior require bench verification.
