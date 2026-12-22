# Verification and test guide

## Automated Django tests
After installing dependencies in the project's virtual environment:
```bat
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py test
```
The integration tests cover device-key authentication, telemetry validation/storage, latest readings, relay command/acknowledgement, SMS event idempotency, CSV export, owner isolation, device key rotation, officer lookup, login/logout and public health endpoint.

## LAN connectivity test
1. Start Django with `runserver 0.0.0.0:8000`.
2. Run `network_check.ps1`.
3. Run `enable_firewall_rule.bat` as Administrator.
4. Open `http://192.168.0.243:8000/api/health/` from a phone connected to the same Wi-Fi. Expected JSON includes `"ok": true`.
5. Upload the new firmware and look for `TCP connection successful`, `Django health endpoint: OK`, then `POST /api/telemetry/ -> HTTP 200`.

## Firmware
Arduino CLI/toolchain and the physical ESP32-S3-CAM, DHT22, MQ135, LDR, relay and SIM900 hardware are not available in the packaging environment. Compile for your exact board and verify every pin against its schematic before wiring. Relay and GSM/alerts are disabled by default. The relay/GSM GPIOs in config are provisional and must be checked. Use a suitable SIM900 supply and do not connect mains loads during initial tests.

## Honest verification scope
Python source is syntax-compiled; JS is syntax-checked; ML training/inference is checked separately when the required Python packages are available. A live Django test run must be completed on the user's computer after dependencies are installed. No claim is made that a physical GSM SMS or relay output has been tested.
