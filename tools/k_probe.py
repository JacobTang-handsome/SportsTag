#!/usr/bin/env python3
"""Capture and inspect SportTag stage K bench logs."""

import argparse
import csv
import json
import math
from pathlib import Path
from statistics import fmean, median, pstdev
from time import monotonic


START = "# SPORTTAG_K1,"
END = "# END,"
COLUMNS = ["timestamp_us", "channel", "x_raw", "y_raw", "z_raw"]


def fields(text, prefix):
    pairs = [item.split("=", 1) for item in text[len(prefix):].split(",")]
    if any(len(pair) != 2 for pair in pairs):
        raise ValueError(f"Malformed frame marker: {text}")
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError(f"Duplicate keys in frame marker: {text}")
    return values


def parse(text):
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(START)]
    ends = [i for i, line in enumerate(lines) if line.startswith(END)]
    if len(starts) != 1 or len(ends) != 1 or ends[0] <= starts[0] + 1:
        raise ValueError("Expected one complete SPORTTAG_K1 frame; save each capture separately")
    start, end = starts[0], ends[0]
    config = fields(lines[start], START)
    footer = fields(lines[end], END)
    device = int(config["id"], 16)
    address = int(config["addr"], 16)
    odr = int(config["odr_hz"])
    high_range = int(config["high_g"])
    window_us = int(config["window_us"])
    if device not in (0x70, 0x73) or address not in (0x6A, 0x6B):
        raise ValueError("Unrecognized device ID or I²C address")
    valid_profiles = {(240, 0), (480, 32), (960, 32), (480, 320)}
    if device == 0x70:
        valid_profiles = {(240, 0), (480, 0), (960, 0)}
    if (odr, high_range) not in valid_profiles or not 0 <= window_us <= 2_100_000:
        raise ValueError("Invalid profile or capture window")
    scales = {"A": (0.000488, 16, "g") if device == 0x73 else (0.000976, 32, "g"),
              "G": (0.14, 4000, "deg/s")}
    if high_range:
        scales["H"] = (0.000976 if high_range == 32 else 0.010417, high_range, "g")
    reader = csv.reader(lines[start + 1:end])
    if next(reader, []) != COLUMNS:
        raise ValueError("Unexpected capture columns")
    channels = {channel: [] for channel in scales}
    previous_timestamp = -1
    for row in reader:
        if len(row) != 5:
            raise ValueError(f"Invalid sample row {reader.line_num}")
        timestamp, channel = int(row[0]), row[1]
        axes = tuple(int(value) for value in row[2:])
        if channel not in channels or not 0 <= timestamp <= window_us:
            raise ValueError(f"Unexpected channel or timestamp in row {reader.line_num}")
        if timestamp < previous_timestamp or (channels[channel] and timestamp <= channels[channel][-1][0]):
            raise ValueError(f"Timestamp order failure in row {reader.line_num}")
        if any(not -32768 <= value <= 32767 for value in axes):
            raise ValueError(f"Raw data outside int16 in row {reader.line_num}")
        previous_timestamp = timestamp
        channels[channel].append((timestamp, axes))
    if sum(map(len, channels.values())) != int(footer["rows"]):
        raise ValueError("Footer count differs from received rows")
    return config, footer, scales, channels


def summarize(samples, scale, full_scale, unit, odr, window_us):
    result = {"samples": len(samples), "unit": unit, "full_scale": full_scale,
              "units_per_lsb": scale, "timing_pass": False}
    if len(samples) < 2:
        return result
    timestamps = [sample[0] for sample in samples]
    deltas = sorted(b - a for a, b in zip(timestamps, timestamps[1:]))
    period = 1_000_000 / odr
    rate = (len(samples) - 1) * 1_000_000 / (timestamps[-1] - timestamps[0])
    count_rate = len(samples) * 1_000_000 / window_us
    p95 = deltas[math.ceil(0.95 * len(deltas)) - 1]
    large_gaps = sum(delta > 1.8 * period for delta in deltas)
    result.update(rate_hz=round(rate, 2), window_rate_hz=round(count_rate, 2),
                  median_interval_us=median(deltas), p95_interval_us=p95,
                  max_interval_us=deltas[-1], gaps_over_1_8_period=large_gaps,
                  timing_pass=(0.95 * odr <= rate <= 1.05 * odr and
                               0.95 * odr <= count_rate <= 1.05 * odr and
                               p95 <= 1.5 * period and large_gaps == 0))
    axes = [sample[1] for sample in samples]
    result["axes"] = [{"mean": round(fmean(axis) * scale, 6),
                       "stddev": round(pstdev(axis) * scale, 6),
                       "min": round(min(axis) * scale, 6),
                       "max": round(max(axis) * scale, 6)} for axis in zip(*axes)]
    result["mean_vector_magnitude"] = round(math.sqrt(sum((fmean(axis) * scale) ** 2 for axis in zip(*axes))), 6)
    result["near_nominal_full_scale_samples"] = sum(
        any(abs(value) * scale >= 0.95 * full_scale for value in row) for row in axes)
    result["near_int16_rail_samples"] = sum(any(abs(value) >= 32760 for value in row) for row in axes)
    return result


def assess(text):
    config, footer, scales, channels = parse(text)
    odr = int(config["odr_hz"])
    window_us = int(config["window_us"])
    measurements = {channel: summarize(channels[channel], *scale, odr, window_us)
                    for channel, scale in scales.items()}
    return {
        "capture": config,
        "firmware_status": footer["status"],
        "capture_timing_pass": (footer["status"] == "ok" and window_us >= 2_000_000 and
                                all(item["timing_pass"] for item in measurements.values())),
        "channels": measurements,
    }


def capture(args):
    try:
        import serial
    except ImportError as error:
        raise ValueError("Install pyserial for live capture (offline assessment uses Python only)") from error
    with serial.Serial(args.port, 115200, timeout=0.5) as device, args.output.open("x", encoding="utf-8") as log:
        device.reset_input_buffer()
        device.write(("l" if args.address == "0x6a" else "h").encode("ascii"))
        deadline = monotonic() + 36
        acknowledged = False
        while monotonic() < deadline:
            raw = device.readline()
            if not raw:
                continue
            line = raw.decode("ascii", errors="replace").rstrip("\r\n")
            log.write(line + "\n")
            if not acknowledged and line.lower() == f"# address,{args.address}":
                acknowledged = True
                device.write(b"p" + args.profile.encode("ascii"))
            if line.startswith("# ERROR,"):
                raise ValueError(f"{line}; partial log saved in {args.output}")
            if line.startswith(END):
                return
    raise ValueError(f"Timed out; partial log saved in {args.output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    receive = commands.add_parser("capture", help="Collect a complete USB serial log and report timing")
    receive.add_argument("--port", required=True)
    receive.add_argument("--address", choices=("0x6a", "0x6b"), default="0x6a", type=str.lower)
    receive.add_argument("--profile", choices=("1", "2", "3", "4"), default="2")
    receive.add_argument("output", type=Path)
    report = commands.add_parser("assess", help="Analyze a log collected via USB")
    report.add_argument("output", type=Path, metavar="LOG")
    args = parser.parse_args()
    try:
        if args.command == "capture":
            capture(args)
        result = assess(args.output.read_text(encoding="utf-8-sig"))
    except (csv.Error, KeyError, ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))
    return 0 if result["capture_timing_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
