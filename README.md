# iQua2 Water Softener & Shutoff Valve — Home Assistant Integration

Modern, async Home Assistant integration for **iQua2**, **MyIqua**, and **Hydrolink** Wi-Fi smart water softeners and integrated whole-house water shutoff valves.

## Supported Brands & Cloud Platforms

EcoWater Systems manufactures connected water treatment systems sold under multiple brands across North America and Europe. Select your app's platform during UI setup:

| App / Cloud Platform | Supported Brands & Models |
| :--- | :--- |
| **iQua2 (`app.iqua2.com`)** *(Default)* | **Whirlpool** (e.g., `WHEC46`, `WHES40`, `WHESCS`), **Rheem** Preferred/Platinum, **EcoWater**, **NorthStar**, **Morton**, **Kenmore** |
| **MyIqua (`api.myiquaapp.com`)** | **Viessmann Aquahome** (Duo Smart), European **iQua** accounts |
| **Hydrolink Home (`app.hydrolinkhome.com` / `.eu`)** | **EcoWater** dealer-installed Hydrolink systems (Americas & Europe) |

---

## Highlights

- **Native Home Assistant Water Valve (`valve.*`):** Uses Home Assistant's first-class `ValveEntity` (`ValveDeviceClass.WATER`) with real-time `opening` / `closing` / `open` / `closed` state tracking—compatible out of the box with HomeKit, Google Home, and leak-shutoff automations.
- **Home Assistant Energy & Water Dashboard Ready:** `Total water used` exposes `device_class: water` and `state_class: total_increasing` in your softener's native unit (`gal` or `L`).
- **Accurate Firmware Scaling & Unit Support:** Fixes known EcoWater/Whirlpool firmware scaling (`capacity_remaining_percent`, `avg_days_between_regens`, `avg_salt_per_regen_lbs`, nested `salt_level`) and automatically honors Imperial (`gal`, `GPM`, `lbs`) vs. Metric (`L`, `L/min`, `kg`).
- **On-Demand Real-Time Flow WebSocket (`switch.*_live_flow_stream`):** Wakes the softener's live telemetry stream (`current_water_flow`) on demand and respects EcoWater's `ratelimit-policy` token bucket.
- **2FA Verification Code & Auto-Reauth Support:** Handles accounts with two-step emailed login codes (`login_code_required`) and persistent JWT refresh-token rotation.
- **Bundled Automation Blueprints:** Includes ready-to-import blueprints for **Emergency Leak & Continuous Flow Auto-Shutoff** and **Vacation / Away Water Shutoff**.
- **One-Click Redacted Diagnostics:** Download scrubbed device JSON directly from Home Assistant to share safely in GitHub issues.

---

## Installation

### Option 1: HACS (Recommended)
1. Open **HACS → Integrations → ⋮ (top right) → Custom repositories**.
2. Paste `https://github.com/nishantkakar/ha-iqua2` and choose category **Integration**.
3. Click **Download** on **iQua2 Water Softener & Shutoff Valve**.
4. **Restart Home Assistant**.
5. Go to **Settings → Devices & Services → Add Integration** and search for **iQua2**.

### Option 2: Manual Installation
1. Copy `custom_components/iqua2` into your Home Assistant `<config>/custom_components/iqua2` folder.
2. Copy `blueprints/automation/iqua2` into `<config>/blueprints/automation/iqua2` (optional, for one-click automations).
3. Restart Home Assistant and add **iQua2** under **Settings → Devices & Services**.

---

## Entities Provided

| Platform | Entities |
| :--- | :--- |
| **Valve** | `Water shutoff valve` *(automatically created when hardware shutoff valve is installed)* |
| **Sensors** | `Total water used` *(Energy Dashboard)*, `Water used today`, `Average daily water use`, `Treated water available`, `Current water flow`, `Peak water flow`, `Softening capacity remaining`, `Salt level`, `Estimated out-of-salt days`, `Inlet water hardness`, `Shutoff valve status`, `Recharge state`, `Days since last regeneration`, `Total regenerations`, `Average days between regenerations`, `Average salt per regeneration`, `Total salt used`, `Days in operation`, `Power outages`, `Wi-Fi signal strength` |
| **Binary Sensors** | `Continuous flow / leak alert` (`moisture`), `Low salt alert`, `Excessive water use alert`, `Resin / cleanser maintenance alert`, `Shutoff valve fault`, `System error`, `Audible alarm`, `Regenerating`, `Cloud connection` |
| **Buttons** | `Regenerate now`, `Schedule regeneration`, `Cancel scheduled regeneration` |
| **Switches** | `Live flow stream` *(opens 5-minute real-time WebSocket stream on demand)* |
| **Selects** | `Efficiency mode`, `Salt type`, `Scheduled regeneration time`, `Maximum days between recharges`, `Continuous flow alert threshold`, `Continuous flow alert duration`, `97% recharge feature` |

---

## Automation Blueprints

Once installed, copy or import the blueprints under `blueprints/automation/iqua2/`:
1. **`leak_detection_auto_shutoff.yaml`** — Connects any Zigbee/Z-Wave/Matter moisture sensor (and/or the softener's own `Continuous flow / leak alert`) directly to `valve.close_valve` with an emergency mobile push notification.
2. **`vacation_away_water_shutoff.yaml`** — Closes your house water valve when Vacation Mode turns on (waiting safely if a regeneration cycle is in progress) and optionally re-opens it when you return.

---

## Architecture & Path to Official Home Assistant Core

All cloud REST and WebSocket protocol logic lives in the standalone, zero-HA-dependency async Python package **`aioiqua2`**. Once `aioiqua2` is published to PyPI, updating `manifest.json` to `"requirements": ["aioiqua2==0.1.0"]` and removing `custom_components/iqua2/vendor/` makes the integration ready for a direct PR to `home-assistant/core`.
