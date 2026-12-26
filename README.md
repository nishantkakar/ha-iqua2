<p align="center">
  <img src="custom_components/iqua2/brand/logo@2x.png" alt="iQua2 Water Softener & Shutoff Valve Logo" width="160" />
</p>

<h1 align="center">iQua2 Water Softener & Shutoff Valve for Home Assistant</h1>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge" alt="HACS" /></a>
  <a href="https://github.com/nishantkakar/ha-iqua2/releases"><img src="https://img.shields.io/github/v/release/nishantkakar/ha-iqua2?style=for-the-badge" alt="GitHub Release" /></a>
  <a href="https://github.com/nishantkakar/ha-iqua2/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/nishantkakar/ha-iqua2/validate.yml?branch=main&style=for-the-badge&label=Hassfest%20%26%20HACS" alt="Validation Status" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nishantkakar/ha-iqua2?style=for-the-badge" alt="License" /></a>
</p>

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
- **On-Demand *or* Always-On 24/7 Live WebSocket Flow:** Choose between rate-limit-friendly on-demand streaming (`switch.*_live_flow_stream` / `iqua2.wake_live_stream` action) or **Always-On 24/7 Live WebSocket** mode in Options.
- **Exact Regeneration History & Cloud Alert Dismissal:** Pulls exact UTC timestamps & cycle durations from `/regeneration-events`, tracks `Regeneration time remaining` & `Media valve phase` (`Service`, `Backwash`, `Brine/Rinse`), and lets you dismiss unread cloud notifications directly from Home Assistant (`Dismiss all alerts` button / `iqua2.dismiss_alerts` action).
- **Accurate Firmware Scaling & Unit Support:** Fixes EcoWater/Whirlpool firmware scaling (`capacity_remaining_percent`, `avg_days_between_regens`, `avg_salt_per_regen_lbs`, `hardness_removed`, nested `salt_level`) and automatically honors Imperial (`gal`, `GPM`, `lbs`) vs. Metric (`L`, `L/min`, `kg`).
- **2FA Verification Code, Reconfigure & Auto-Reauth:** Supports emailed two-step login codes (`login_code_required`), in-place `⋮ → Reconfigure`, and persistent JWT refresh-token rotation.
- **Bundled Automation Blueprints & Redacted Diagnostics:** Ready-to-import blueprints for **Emergency Leak & Continuous Flow Auto-Shutoff** and **Vacation / Away Water Shutoff**, plus one-click scrubbed diagnostics export.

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
2. Copy `blueprints/automation/iqua2` into `<config>/blueprints/automation/iqua2` (optional).
3. Restart Home Assistant and add **iQua2** under **Settings → Devices & Services**.

---

## Entities & Actions Provided (49 Entities + 2 Actions)

| Platform | Entities |
| :--- | :--- |
| **Valve (1)** | `Water shutoff valve` *(automatically created when hardware shutoff valve is installed)* |
| **Sensors (27)** | `Total water used` *(Energy Dashboard)*, `Water used today`, `Average daily water use`, `Treated water available`, `Current water flow`, `Peak water flow`, `Softening capacity remaining`, `Salt level`, `Estimated out-of-salt days`, `Estimated out-of-salt date`, `Inlet water hardness`, `Shutoff valve status`, `Recharge state`, `Media valve phase`, `Regeneration time remaining`, `Last regeneration`, `Days since last regeneration`, `Total regenerations`, `Average days between regenerations`, `Average salt per regeneration`, `Total salt used`, `Hardness removed since last regeneration`, `Total hardness removed`, `Unread cloud alerts`, `Days in operation`, `Power outages`, `Wi-Fi signal strength` |
| **Binary Sensors (9)** | `Continuous flow / leak alert` (`moisture`), `Low salt alert`, `Excessive water use alert`, `Resin / cleanser maintenance alert`, `Shutoff valve fault`, `System error`, `Audible alarm`, `Regenerating`, `Cloud connection` |
| **Buttons (4)** | `Regenerate now`, `Schedule regeneration`, `Cancel scheduled regeneration`, `Dismiss all alerts` |
| **Switches (1)** | `Live flow stream` *(opens real-time WebSocket stream on demand or indicates active 24/7 stream)* |
| **Selects (8)** | `Efficiency mode`, `Salt type`, `Scheduled regeneration time`, `Maximum days between recharges`, `Continuous flow alert threshold`, `Continuous flow alert duration`, `Inlet water hardness setting` *(disabled by default)*, `97% recharge feature` *(disabled by default)* |
| **Actions (2)** | `iqua2.wake_live_stream` *(wake live flow for `15–3600s` from any automation)*, `iqua2.dismiss_alerts` |

---

## One-Click Automation Blueprints

Go to **Settings → Automations & Scenes → Blueprints → Import Blueprint** and paste:
- **Emergency Leak & Continuous Flow Auto-Shutoff:** `https://github.com/nishantkakar/ha-iqua2/blob/main/blueprints/automation/iqua2/leak_detection_auto_shutoff.yaml`
- **Vacation / Extended Away Water Shutoff:** `https://github.com/nishantkakar/ha-iqua2/blob/main/blueprints/automation/iqua2/vacation_away_water_shutoff.yaml`

---

## Architecture & Path to Official Home Assistant Core

All cloud REST and WebSocket protocol logic lives in the standalone, zero-HA-dependency async Python package **[`aioiqua2`](https://github.com/nishantkakar/aioiqua2)**. Once `aioiqua2` is published to PyPI, updating `manifest.json` to `"requirements": ["aioiqua2==0.2.0"]` and removing `custom_components/iqua2/vendor/` makes the integration ready for a direct PR to `home-assistant/core`.
