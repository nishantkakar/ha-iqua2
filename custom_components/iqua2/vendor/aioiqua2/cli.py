"""Command-line interface for testing aioiqua2 directly against hardware."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

from .client import Iqua2Client
from .const import ApiRegion


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aioiqua2",
        description="CLI for iQua2 / MyIqua / Hydrolink smart water softeners and shutoff valves",
    )
    parser.add_argument(
        "--email",
        default=os.environ.get("IQUA2_EMAIL"),
        help="Account email (defaults to $IQUA2_EMAIL)",
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("IQUA2_PASSWORD"),
        help="Account password (defaults to $IQUA2_PASSWORD)",
    )
    parser.add_argument(
        "--region",
        default=ApiRegion.IQUA2.value,
        choices=[r.value for r in ApiRegion],
        help="Cloud region (default: iqua2)",
    )

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Show normalized softener telemetry and valve state")
    sub.add_parser("diagnostics", help="Export PII-redacted JSON diagnostics payload")

    live_p = sub.add_parser("live", help="Stream live WebSocket updates")
    live_p.add_argument("--seconds", type=float, default=15.0, help="Duration in seconds")

    valve_p = sub.add_parser("valve", help="Open or close the whole-house water shutoff valve")
    valve_p.add_argument("action", choices=["open", "close"])
    valve_p.add_argument(
        "--yes",
        action="store_true",
        help="Confirm physical actuation of the whole-house water valve",
    )

    regen_p = sub.add_parser("regenerate", help="Trigger, schedule, or cancel regeneration")
    regen_p.add_argument("action", choices=["now", "schedule", "cancel"])
    return parser


async def _async_main(args: argparse.Namespace) -> int:
    if not args.email or not args.password:
        print("Error: Provide --email/--password or set IQUA2_EMAIL and IQUA2_PASSWORD.", file=sys.stderr)
        return 2

    async with Iqua2Client(args.email, args.password, region=args.region) as client:
        devices = await client.get_devices()
        if not devices:
            print("No devices found on this account.", file=sys.stderr)
            return 1

        dev_id = str(devices[0]["id"])

        if args.command == "status":
            snap = await client.get_device_snapshot(
                dev_id,
                include_settings=True,
                include_extended=True,
            )
            print(f"Device:       {snap.manufacturer} — {snap.model} ({snap.part_number or 'N/A'})")
            print(f"Online:       {snap.is_online} (RSSI: {snap.wifi_rssi_dbm} dBm)")
            print(f"Firmware:     {snap.firmware_version} | Wi-Fi: {snap.wifi_firmware_version}")
            print(
                f"Water Valve:  installed={snap.water_shutoff_valve.is_installed} "
                f"status={snap.water_shutoff_valve.status.value} "
                f"moving={snap.water_shutoff_valve.is_moving}"
            )
            print(
                f"Flow Rate:    {snap.current_water_flow_gpm:.2f} GPM "
                f"({snap.current_water_flow_lpm:.2f} L/min)"
            )
            print(
                f"Used Today:   {snap.water_used_today_gal:.0f} gal "
                f"({snap.water_used_today_l:.0f} L) | "
                f"Avg Daily: {snap.avg_daily_use_gal:.0f} gal"
            )
            print(
                f"Total Used:   {snap.total_water_used_gal:.0f} gal "
                f"({snap.total_water_used_l:.0f} L)"
            )
            print(
                f"Available:    {snap.treated_water_available_gal:.0f} gal "
                f"({snap.capacity_remaining_percent}% capacity remaining)"
            )
            print(
                f"Salt Level:   {snap.salt_level_percent}% "
                f"(~{snap.out_of_salt_days} days remaining, est. {snap.estimated_out_of_salt_at}) | "
                f"Hardness: {snap.hardness_gpg} GPG"
            )
            print(
                f"Regeneration: state={snap.recharge_state} (phase={snap.current_media_valve_state}) | "
                f"last={snap.last_regeneration_at} ({snap.days_since_last_regeneration}d ago) | "
                f"{snap.total_regenerations} total (avg every {snap.avg_days_between_regenerations}d, "
                f"{snap.avg_salt_per_regen_lbs} lbs/regen)"
            )
            print(
                f"Alerts:       unread={snap.unread_alerts_count} | "
                f"leak/flow={snap.alerts.flow_monitor_alert} "
                f"low_salt={snap.alerts.low_salt_alert} "
                f"resin={snap.alerts.resin_alert} "
                f"error={snap.alerts.error_code_alert}"
            )
            return 0

        if args.command == "diagnostics":
            snap = await client.get_device_snapshot(dev_id, include_settings=True)
            print(json.dumps(snap.redacted_diagnostics(), indent=2))
            return 0

        if args.command == "live":
            print(f"Streaming live updates for {args.seconds:.0f}s...")
            await client.stream_live_updates(
                dev_id,
                lambda name, frame: print(f"  [WS] {name} = {frame.get('value')!r}"),
                duration_seconds=args.seconds,
            )
            return 0

        if args.command == "valve":
            if not args.yes:
                print(
                    f"Refusing to {args.action} whole-house water valve without --yes confirmation.",
                    file=sys.stderr,
                )
                return 2
            if args.action == "open":
                res = await client.open_water_shutoff_valve(dev_id)
            else:
                res = await client.close_water_shutoff_valve(dev_id)
            print(json.dumps(res, indent=2))
            return 0

        if args.command == "regenerate":
            if args.action == "now":
                res = await client.start_regeneration(dev_id)
            elif args.action == "schedule":
                res = await client.schedule_regeneration(dev_id)
            else:
                res = await client.cancel_scheduled_regeneration(dev_id)
            print(json.dumps(res, indent=2))
            return 0

    return 0


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_async_main(args)))


if __name__ == "__main__":
    main()
