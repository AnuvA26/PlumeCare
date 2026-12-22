# PoultryWatch — Complete IoT Poultry Farm Monitoring Project

This package contains the Django web application, ESP32-S3-CAM firmware, Random Forest training/inference code, educational synthetic CSV data, and Windows setup/network troubleshooting scripts.

**Configured LAN values from the supplied setup**
- Django computer: `192.168.0.243`
- ESP32 address observed in Serial Monitor: `192.168.0.196`
- Django TCP port: `8000`
- Server URL: `http://192.168.0.243:8000`

These IP addresses may change if the router assigns new DHCP leases. Reserve the PC's address in the router or update the firmware configuration if it changes.

## 1. What is included

- Django user registration, login and logout.
- Django superuser/admin panel.
- Per-user device registration and unique API key generation.
- Eight environmental sensor values: two DHT22, two MQ135 and two LDR channels.
- Live dashboard, latest readings and historical charts.
- CSV export from Django's database.
- Two-channel manual relay command queue and ESP32 acknowledgement.
- SIM900 SMS status reporting and SMS history.
- Administrator-managed geographic areas and agricultural officer contacts.
- Server-side Random Forest classification integration.
- Model training and evaluation script.
- Educational synthetic dataset clearly identified as synthetic.
- ESP32 firmware without any SD card code.
- Public `/api/health/` endpoint for LAN diagnostics.
- Windows Firewall and network-check scripts.

## 2. Windows installation

Install 64-bit Python 3.12 or 3.13 and select **Add Python to PATH**. Extract the ZIP into a normal writable folder and open the `PoultryFarm` directory.

Double-click `setup_windows.bat`. It creates a virtual environment, installs dependencies, migrates the database, runs Django checks and runs the automated tests.

Or run in Command Prompt:

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py test
```

Create the administrator account by running `create_admin.bat`, or:

```bat
.venv\Scripts\python.exe manage.py createsuperuser
```

Start the server with `start_server.bat`, or:

```bat
.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
```

Open:
- On the Django computer: `http://127.0.0.1:8000/`
- On another device on the same Wi-Fi: `http://192.168.0.243:8000/`
- Admin: `http://192.168.0.243:8000/admin/`
- LAN health check: `http://192.168.0.243:8000/api/health/`

## 3. Fixing ESP32 `POST /api/telemetry/ failed: -1`

The previous firmware returned `-1` for multiple local pre-check failures and did not print the HTTP transport error description. The updated firmware now:
- Distinguishes Wi-Fi disconnected, missing device key and HTTP initialization failures.
- Prints `HTTPClient.errorToString()` for negative transport errors.
- Tests TCP reachability to `192.168.0.243:8000`.
- Calls the public Django `/api/health/` endpoint before telemetry.
- Prints ESP32 IP, gateway, subnet, RSSI and Django destination.
- Uses longer connection and response timeouts.
- Does not use SD card, `SD_MMC`, `FS.h`, CSV logging or a local SD download page.

**Important diagnosis:** `HTTPClient` error `-1` is normally a connection-refused transport error. Since your browser can load the website, that only proves the browser can reach Django; it does not prove that another Wi-Fi client can reach the PC's TCP port. The likely causes are Windows Firewall, Django bound to localhost, a changed PC IP, or router guest/client/AP isolation. A wrong device key normally produces an HTTP `401` response and a Django POST log entry, not a TCP connection-refused error.

Follow this exact order:

1. Start Django with `runserver 0.0.0.0:8000`.
2. Open PowerShell in the project folder and run:

   ```powershell
   .\network_check.ps1
   ```

   The listener should show `0.0.0.0` on port `8000`, not only `127.0.0.1`.

3. Right-click `enable_firewall_rule.bat` and choose **Run as administrator**. This adds an inbound TCP 8000 rule for the Windows Private network profile.
4. Confirm the Windows Wi-Fi network is marked **Private**.
5. From a phone connected to the same Wi-Fi (not mobile data or a guest Wi-Fi), open:

   `http://192.168.0.243:8000/api/health/`

   Expected JSON contains `"ok": true`.

6. Upload the updated firmware. The Serial Monitor should show:
   - `TCP connection successful`
   - `Django health endpoint: OK`
   - `POST /api/telemetry/ -> HTTP 200`

If the phone cannot open the health URL, the ESP32 cannot reach Django either. Check firewall, router client/AP isolation, guest network settings, and the computer's current IP address.

## 4. ESP32 firmware setup

Open `firmware/PoultryMonitor/PoultryMonitor.ino` in Arduino IDE 2.x.

Install:
- ESP32 by Espressif Systems (3.x).
- Adafruit DHT sensor library.
- Adafruit Unified Sensor.
- ArduinoJson 7.x.

The ZIP contains a placeholder `config.h`. Edit it locally with your Wi-Fi name/password, registered device key, and SMS recipient number. The private credentials from the previously uploaded configuration are deliberately not included in this ZIP.

Relevant configuration:

```cpp
static const char WIFI_SSID[] = "YOUR_WIFI_NAME";
static const char WIFI_PASSWORD[] = "YOUR_WIFI_PASSWORD";
#define SERVER_HOST "192.168.0.243"
#define SERVER_PORT 8000
static const char SERVER_URL[] = "http://192.168.0.243:8000";
static const char DEVICE_KEY[] = "PASTE_DEVICE_KEY_HERE";
static const char PHONE_NUMBER[] = "+8801XXXXXXXXX";
```

If your computer IP changes, update `SERVER_HOST` and `SERVER_URL` together (and `SERVER_PORT` if you change the port). Existing older `config.h` files without `SERVER_HOST`/`SERVER_PORT` use the firmware defaults of `192.168.0.243:8000`. Upload and open Serial Monitor at `115200` baud.

### Sensor and provisional control GPIOs

| Component | GPIO | Notes |
|---|---:|---|
| DHT22 #1 | 4 | Existing pin from supplied firmware |
| DHT22 #2 | 5 | Existing pin |
| MQ135 #1 AO | 1 | Existing pin |
| MQ135 #2 AO | 2 | Existing pin |
| LDR #1 AO | 6 | Existing pin |
| LDR #2 AO | 7 | Existing pin |
| Relay IN1 | 8 | Provisional; verify exact board |
| Relay IN2 | 9 | Provisional; verify exact board |
| SIM900 TX → ESP RX | 17 | Provisional UART pin |
| SIM900 RX ← ESP TX | 18 | Provisional UART pin |

The relay and SIM900 GPIOs are provisional because the exact ESP32-S3-CAM board schematic has not been supplied. Verify exposed GPIOs and board pin conflicts before wiring. The firmware intentionally starts with relays, GSM and alerts disabled.

**Electrical safety:** Do not connect 5 V analog outputs directly to ESP32 pins. Ensure all analog signals stay within the ESP32 ADC input limits. MQ135 heater supply, warm-up and calibration are required. SIM900 needs a compatible 2G network/SIM and a suitable supply capable of handling GSM current peaks; check the carrier board's voltage and UART logic requirements. Test relays first with LEDs or low-voltage loads. Do not wire mains loads without qualified assistance. Review equipment fail-safe requirements before connecting ventilation or heating.

## 5. Register a device

1. Create a farmer account at the website.
2. Log in.
3. Add a device on the dashboard.
4. Copy the generated device key immediately.
5. Paste the key into `firmware/PoultryMonitor/config.h`.
6. Upload the ESP32 firmware.

The server stores a SHA-256 hash of the key, not the raw key. If the key is exposed or lost, rotate it from the dashboard and update the firmware. Device keys are different from user login passwords.

## 6. SIM900 and SMS

The SIM900 module sends SMS directly from the ESP32 to the phone number configured in firmware. Django stores the SMS attempt status and displays the history on the dashboard. The status `submitted` means the modem accepted the SMS submission; it does not prove that the handset received it.

`GSM_ENABLED` and `ALERTS_ENABLED` are false by default. Enable only after checking SIM900 wiring, 2G availability, supply, recipient number and alert criteria. Example temperature/humidity thresholds in `config.h` are bench-test placeholders, not poultry health recommendations. MQ135/LDR alerts remain separately disabled until sensor calibration and measurement direction are confirmed. Alerts have a cooldown to reduce repeated messages.

SMS status events are buffered in ESP32 RAM while Wi-Fi is unavailable. A reboot or full queue can lose pending status updates. The SMS itself can still be attempted over GSM independently of Wi-Fi.

## 7. Relay control

The dashboard queues a relay command. The ESP32 polls Django and acknowledges the command after setting the GPIO. Relay control is disabled by default. Verify exact pinout, active-high/active-low behavior, electrical isolation and the safe state for the connected equipment before enabling. The firmware's command-poll timeout turns outputs off as a prototype fail-safe; this may not be the safe state for every farm device. Keep manual override and independent safety controls.

## 8. Agricultural officer directory

Log into `/admin/` using the superuser. Add geographic `Area` records (division, district, upazila, optional union), then add `AgriculturalOfficer` records linked to an area. Add only verified names, designations, office names, phone numbers and addresses. Users select their area on the Agricultural Officers page and see matching active contacts. This is administrative-area matching; it is not GPS nearest-distance calculation unless coordinates and distance logic are added.

## 9. AI training

The app runs without a trained model and displays `Not trained`. The package includes `data/synthetic_poultry_dataset.csv` for educational software practice only. Its labels are simulated and must not be used as research evidence or poultry safety guidance.

Train the included sample dataset:

```bat
.venv\Scripts\python.exe -m ml.train data\synthetic_poultry_dataset.csv
```

Or train your own CSV with the required eight sensor columns, a `timestamp` column and an expert-validated `label` column containing `Normal`, `Warning` or `Critical`:

```bat
.venv\Scripts\python.exe -m ml.train data\your_labeled_data.csv
```

Training uses chronological 60/20/20 train/validation/test splits, reports per-class precision/recall/F1, confusion matrices and feature importance, and compares against a Decision Tree baseline. The model classifies current conditions, not future conditions. True forecasting requires lagged/time-window features and future targets. Reserve independent real measurements for final evaluation. Do not interpret MQ135 ADC as ammonia ppm or LDR ADC as lux without calibration. The model is advisory and does not automatically control relays or send SMS.

## 10. API endpoints

Device endpoints use the `X-Device-Key` header and JSON. Browser endpoints use the logged-in Django session; POST requests use CSRF protection.

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health/` | GET | Public LAN health check; no sensitive data |
| `/api/telemetry/` | POST | Receive sensor values |
| `/api/sms-status/` | POST | Store SMS attempt status |
| `/api/device/commands/` | GET | Return pending relay commands |
| `/api/device/ack/` | POST | Receive relay acknowledgement |
| `/api/latest/<id>/` | GET | Dashboard latest/history/SMS status |
| `/api/relay/<id>/` | POST | Queue a user relay command |
| `/api/history/<id>/download/` | GET | Export stored sensor data as CSV |
| `/officers/` | GET | Area-based agricultural officer directory |

## 11. Security and deployment notes

The uploaded earlier `config.h` contained live Wi-Fi credentials and a device key. They are intentionally omitted from this archive. Change the Wi-Fi password and rotate/revoke the exposed device key before continuing. Keep your actual `config.h` private.

This is a local development prototype. Do not port-forward Django's development server to the public internet. HTTP on a LAN does not encrypt credentials or sensor data. Real deployment requires HTTPS, a production WSGI/ASGI server, secure secrets, database backups, monitoring, rate limits and safety review. Do not rely on the prototype as the sole poultry environmental alarm.

## 12. Verification scope

Python source files are syntax-compiled; the included Random Forest pipeline is run against the included synthetic dataset. The Django runtime test suite is included but could not be executed in the packaging environment because Django could not be downloaded (network/DNS unavailable). Arduino compilation and physical ESP32/SIM900/relay tests also require your local toolchain and hardware. No claim is made that real LAN connectivity or physical outputs have been verified from this environment.
