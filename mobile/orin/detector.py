"""Passive, headless Wi-Fi Remote ID receiver for the Orin."""

import argparse
from contextlib import suppress
from dataclasses import dataclass, field
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import signal
import struct
import subprocess
import threading
import time

from c5_transport import put_awareness_snapshot, read_awareness_config


DWELL_SECONDS = 3
LOCK_SECONDS = 120
AIRCRAFT_MAX_AGE = 30
GROUND_RETENTION = 300
MAX_TRACKS = 128
MAX_FRAME = 2304
DEFAULT_CHANNELS = (6, 1, 11, 149)
WIFI_FILTER = "(wlan[0] & 0xfc = 0x80) or (wlan[0] & 0xfc = 0xd0)"
PCAP_CLOCKS = {
    b"\xd4\xc3\xb2\xa1": ("<", 1000000),
    b"\xa1\xb2\xc3\xd4": (">", 1000000),
    b"\x4d\x3c\xb2\xa1": ("<", 1000000000),
    b"\xa1\xb2\x3c\x4d": (">", 1000000000),
}


class PcapReader:
    """Incrementally read classic radiotap captures without blocking channel changes."""

    def __init__(self):
        self.pending = bytearray()
        self.header = None
        self.tick = None
        self.snaplen = None

    def feed(self, chunk):
        self.pending.extend(chunk)
        if self.header is None:
            if len(self.pending) < 24:
                return
            try:
                order, self.tick = PCAP_CLOCKS[bytes(self.pending[:4])]
            except KeyError:
                raise ValueError("Capture must be a classic pcap stream.") from None
            self.snaplen, link = struct.unpack_from(order + "II", self.pending, 16)
            if link & 0xFFFF != 127 or not 1 <= self.snaplen <= 262144:
                raise ValueError("Capture must contain Wi-Fi radiotap frames.")
            self.header = struct.Struct(order + "IIII")
            del self.pending[:24]
        offset = 0
        while len(self.pending) - offset >= self.header.size:
            seconds, fraction, saved, original = self.header.unpack_from(self.pending, offset)
            if saved > self.snaplen or saved > original or fraction >= self.tick:
                raise ValueError("Invalid pcap packet header.")
            start = offset + self.header.size
            end = start + saved
            if end > len(self.pending):
                break
            yield seconds * 1000 + (fraction * 1000 // self.tick), bytes(self.pending[start:end])
            offset = end
        if offset:
            del self.pending[:offset]


def radiotap(packet):
    if len(packet) < 8 or packet[0] != 0:
        return None, b""
    length, present = struct.unpack_from("<HI", packet, 2)
    if length < 8 or length > len(packet):
        return None, b""
    offset = 8
    word = present
    while word & (1 << 31):
        if offset + 4 > length:
            return None, b""
        word = struct.unpack_from("<I", packet, offset)[0]
        offset += 4
    if present & 1:
        offset = (offset + 7) // 8 * 8 + 8
    flags = packet[offset] if present & 2 and offset < length else 0
    offset += bool(present & 2) + bool(present & 4)
    offset = (offset + 1) // 2 * 2
    frequency = None
    if present & 8:
        if offset + 4 > length:
            return None, b""
        frequency = struct.unpack_from("<H", packet, offset)[0]
    if flags & 0x40:
        return frequency, b""
    last = len(packet) - (4 if flags & 0x10 else 0)
    return frequency, packet[length:last]


def point(message, offset, observed_at):
    latitude, longitude = struct.unpack_from("<ii", message, offset)
    if not -900000000 <= latitude <= 900000000 or not -1800000000 <= longitude <= 1800000000:
        return None
    if latitude == longitude == 0:
        return None
    return {"latitude": latitude / 1e7, "longitude": longitude / 1e7, "observedAt": observed_at}


def message_pack(frame):
    """Return the packed RID body for ASTM Beacon or Wi-Fi NAN follow-up."""
    kind = frame[0] & 0xfc
    if frame[0] & 3 or frame[1] & 0x40:
        return None
    if kind == 0x80:
        offset = 36
        while offset + 2 <= len(frame):
            element, size = frame[offset:offset + 2]
            start, end = offset + 2, offset + 2 + size
            if end > len(frame):
                return None
            if element == 221 and size >= 8 and frame[start:start + 4] == b"\xfa\x0b\xbc\x0d":
                return frame[start + 5:end]
            offset = end
    elif (
        kind == 0xd0
        and frame[4:10] == b"\x51\x6f\x9a\x01\x00\x00"
        and frame[24:30] == b"\x04\x09\x50\x6f\x9a\x13"
    ):
        offset = 30
        while offset + 3 <= len(frame):
            attribute, size = struct.unpack_from("<BH", frame, offset)
            start, end = offset + 3, offset + 3 + size
            if end > len(frame):
                return None
            if attribute == 3 and size >= 14 and frame[start:start + 6] == b"\x88\x69\x19\x9d\x92\x09":
                instance, _, control, length = frame[start + 6:start + 10]
                if instance == 1 and control == 0x10 and length == size - 10:
                    return frame[start + 11:end]
            offset = end
    return None


def decode(packet, observed_at):
    frequency, frame = radiotap(packet)
    if len(frame) < 24:
        return frequency, None, {}
    packed = message_pack(frame)
    if not packed or len(packed) < 3:
        return frequency, None, {}
    header, width, count = packed[:3]
    if header not in (0xf0, 0xf1, 0xf2) or width != 25 or not 1 <= count <= 9 or len(packed) != 3 + width * count:
        return frequency, None, {}
    source = frame[10:16]
    if source[0] & 1 or not any(source):
        return frequency, None, {}
    positions = {}
    basic_id = False
    for offset in range(3, len(packed), width):
        item = packed[offset:offset + width]
        if item[0] & 0xf > 2:
            continue
        kind = item[0] >> 4
        if kind == 0 and item[1] >> 4 in (1, 2, 3, 4):
            basic_id = basic_id or bool(item[2:22].strip(b"\0 "))
        elif kind == 1 and (aircraft := point(item, 5, observed_at)):
            positions["aircraft"] = aircraft
        elif kind == 4 and (ground := point(item, 2, observed_at)):
            location_type = item[1] & 3
            if location_type == 0:
                positions["takeoff"] = ground
            elif location_type in (1, 2):
                positions["controller"] = ground
                positions["controllerKind"] = "dynamic" if location_type == 1 else "fixed"
    return frequency, source if positions or basic_id else None, positions


class Scan:
    def __init__(self, channels, now, dwell=DWELL_SECONDS, lock=LOCK_SECONDS):
        self.channels = tuple(channels)
        self.index = 0
        self.dwell = dwell
        self.lock = lock
        self.deadline = now + dwell
        self.target = None

    @property
    def channel(self):
        return self.channels[self.index]

    def heard(self, source, now):
        if self.target is None or self.target == source:
            self.target = source
            self.deadline = now + self.lock

    def advance(self, now):
        if now >= self.deadline:
            self.index = (self.index + 1) % len(self.channels)
            self.target = None
            self.deadline = now + self.dwell
            return True
        return False


@dataclass
class Track:
    seen: int
    positions: dict = field(default_factory=dict)


class Tracks:
    def __init__(self):
        self.key = secrets.token_bytes(32)
        self.items = {}

    def observe(self, source, seen, positions):
        track_id = hmac.new(self.key, source, hashlib.sha256).hexdigest()[:24]
        if track_id not in self.items:
            if len(self.items) >= MAX_TRACKS:
                del self.items[min(self.items, key=lambda key: self.items[key].seen)]
            self.items[track_id] = Track(seen)
        track = self.items[track_id]
        if seen < track.seen:
            return
        track.seen = seen
        if "controller" in positions:
            track.positions.pop("controllerKind", None)
        track.positions.update(positions)

    def current(self, now):
        entries = []
        for track_id, track in list(self.items.items()):
            if now >= track.seen + (AIRCRAFT_MAX_AGE + GROUND_RETENTION) * 1000:
                del self.items[track_id]
                continue
            positions = dict(track.positions)
            aircraft = positions.get("aircraft")
            if aircraft and now >= aircraft["observedAt"] + AIRCRAFT_MAX_AGE * 1000:
                del positions["aircraft"]
            if positions:
                entries.append({"id": track_id, "lastSeenAt": track.seen, **positions})
        return sorted(entries, key=lambda entry: entry["id"])


class Publisher:
    """One current snapshot. HTTPS latency stays outside the receiver loop."""

    def __init__(self, config):
        self.config = config
        self.stop = threading.Event()
        self.latest = []
        self.thread = None
        self.errors = 0
        self.published_snapshots = 0

    def __enter__(self):
        if self.config:
            self.thread = threading.Thread(target=self.run, daemon=True)
            self.thread.start()
        return self

    def __exit__(self, *unused):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=7)

    def run(self):
        last = []
        attempted = False
        while not self.stop.wait(1):
            latest = self.latest
            if latest == last and (latest or not attempted):
                continue
            attempted = True
            if self.send(latest):
                last = latest
                attempted = bool(latest)
        if attempted:
            self.send([])

    def send(self, latest):
        now = time.time_ns() // 1000000
        try:
            put_awareness_snapshot(self.config, {"sampledAt": now, "detections": latest})
            if latest:
                self.published_snapshots += 1
            return True
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            self.errors += 1
            return False


def prepare_channels(interface, channels):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,15}", interface):
        raise ValueError("Provide a Linux Wi-Fi interface name.")
    sysfs = Path("/sys/class/net") / interface / "device"
    usb = next((p for p in sysfs.resolve().parents if (p / "idVendor").is_file()), None)
    if not usb or ((usb / "idVendor").read_text().strip(), (usb / "idProduct").read_text().strip()) != ("0e8d", "7610"):
        raise ValueError("The requested interface is not the approved MediaTek Panda USB receiver.")
    detail = subprocess.check_output(["iw", "dev", interface, "info"], text=True, timeout=3)
    phy = re.search(r"\bwiphy (\d+)", detail)
    if not re.search(r"^\s*type monitor\s*$", detail, re.MULTILINE) or not phy:
        raise ValueError("Prepare the Panda in monitor mode before starting the receiver.")
    if subprocess.check_output(["ip", "-o", "-4", "route", "show", "dev", interface], timeout=3).strip():
        raise ValueError("The receiver interface still has an IPv4 route.")
    info = subprocess.check_output(["iw", "phy", "phy" + phy[1], "info"], text=True, timeout=3)
    legal = {
        int(match[2]): int(match[1])
        for line in info.splitlines()
        if (match := re.search(r"(\d+) MHz \[(\d+)\]", line)) and "(disabled)" not in line
    }
    missing = sorted(set(channels) - legal.keys())
    if missing:
        raise ValueError("Panda cannot passively tune the requested channels: " + ", ".join(map(str, missing)))
    return {channel: legal[channel] for channel in channels}


def tune(interface, channel, privileged):
    subprocess.run(
        [*privileged, "iw", "dev", interface, "set", "channel", str(channel), "HT20"],
        check=True, timeout=3,
    )


def replay(path):
    counts = {"frames": 0, "decoded": 0, "aircraft": 0, "controller": 0, "takeoff": 0, "invalid": 0}
    parser = PcapReader()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(65536), b""):
            for at, packet in parser.feed(chunk):
                counts["frames"] += 1
                try:
                    _, sender, positions = decode(packet, at)
                except (ValueError, TypeError, IndexError, struct.error, UnicodeError):
                    counts["invalid"] += 1
                    continue
                if sender:
                    counts["decoded"] += 1
                    for kind in ("aircraft", "controller", "takeoff"):
                        counts[kind] += kind in positions
    if parser.pending or not parser.header:
        raise ValueError("The pcap file is incomplete.")
    print(json.dumps(counts, sort_keys=True), flush=True)
    return counts


def live(args):
    config = read_awareness_config(args.awareness_config) if args.awareness_config else None
    frequencies = prepare_channels(args.interface, args.channels)
    privileged = ["sudo", "-n", "--"] if args.sudo else []
    absolute_capture = Path(args.tcpdump).resolve(strict=True)
    if args.sudo and str(absolute_capture) not in {"/usr/bin/tcpdump", "/usr/sbin/tcpdump"}:
        raise ValueError("Privileged capture requires the system-installed tcpdump.")
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    start = time.monotonic()
    scan = Scan(args.channels, start, lock=args.lock_seconds)
    tune(args.interface, scan.channel, privileged)
    parser = PcapReader()
    tracks = Tracks()
    counts = {"frames": 0, "decoded": 0, "wrong_channel": 0, "invalid": 0, "tunes": 1}
    command = [
        *privileged, str(absolute_capture), "-p", "-i", args.interface, "-s", str(MAX_FRAME),
        "-U", "-B", "512", "-w", "-", WIFI_FILTER,
    ]
    child = subprocess.Popen(command, stdout=subprocess.PIPE)
    try:
        with Publisher(config) as publisher, selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            next_snapshot = start
            while not stop.is_set():
                now = time.monotonic()
                if args.duration and now >= start + args.duration:
                    break
                if scan.advance(now):
                    tune(args.interface, scan.channel, privileged)
                    counts["tunes"] += 1
                if now >= next_snapshot:
                    publisher.latest = tracks.current(time.time_ns() // 1000000)
                    next_snapshot = now + 0.5
                if not selector.select(timeout=0.2):
                    continue
                chunk = os.read(child.stdout.fileno(), 65536)
                if not chunk:
                    raise RuntimeError("Packet capture stopped unexpectedly.")
                for at, packet in parser.feed(chunk):
                    counts["frames"] += 1
                    wall = time.time_ns() // 1000000
                    if not -5000 <= wall - at < 5000:
                        continue
                    try:
                        frequency, sender, positions = decode(packet, at)
                    except (ValueError, TypeError, IndexError, struct.error, UnicodeError):
                        counts["invalid"] += 1
                        continue
                    if sender is None:
                        continue
                    if frequency != frequencies[scan.channel]:
                        counts["wrong_channel"] += 1
                        continue
                    counts["decoded"] += 1
                    scan.heard(sender, time.monotonic())
                    tracks.observe(sender, at, positions)
        counts["publish_errors"] = publisher.errors
        if config:
            counts["published_snapshots"] = publisher.published_snapshots
    finally:
        with suppress(ProcessLookupError):
            child.terminate()
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=3)
        child.stdout.close()
        print(json.dumps(counts, sort_keys=True), flush=True)


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    replay_parser = modes.add_parser("replay", help="Decode an offline radiotap classic pcap.")
    replay_parser.add_argument("path")
    live_parser = modes.add_parser("live", help="Capture on an already prepared Panda monitor interface.")
    live_parser.add_argument("--interface", required=True)
    live_parser.add_argument("--tcpdump", required=True)
    live_parser.add_argument("--channels", type=int, nargs="+", default=DEFAULT_CHANNELS)
    live_parser.add_argument("--lock-seconds", type=int, default=LOCK_SECONDS)
    live_parser.add_argument("--duration", type=int, default=0)
    live_parser.add_argument("--sudo", action="store_true", help="Use an already authorized sudo session for iw and tcpdump.")
    live_parser.add_argument("--awareness-config")
    args = parser.parse_args()
    try:
        if args.mode == "replay":
            replay(args.path)
        else:
            if not 1 <= len(args.channels) <= 14 or len(set(args.channels)) != len(args.channels):
                parser.error("Use a short list of unique channels.")
            if not 1 <= args.lock_seconds <= 600 or not 0 <= args.duration <= 3600:
                parser.error("Use a lock of 1–600 seconds and a duration of 0–3600 seconds.")
            live(args)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + "\n")


if __name__ == "__main__":
    cli()
