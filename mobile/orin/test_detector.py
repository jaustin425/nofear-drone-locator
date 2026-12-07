import io
import struct
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from detector import PcapReader, Scan, Tracks, decode, replay


SOURCE = b"\x02\x00\x00\x00\x00\x03"
AT = 1800000000000


def fixture(kind="beacon", ground_type=0):
    basic_id = b"\x02\x12" + b"SYNTHETIC-C5-DRONE".ljust(20, b"\0") + bytes(3)
    aircraft = bytearray(25)
    aircraft[0] = 0x12
    struct.pack_into("<ii", aircraft, 5, 341234567, -1182345678)
    ground = bytearray(25)
    ground[:2] = bytes((0x42, ground_type))
    struct.pack_into("<ii", ground, 2, 341236789, -1182398765)
    packed = b"\xf2\x19\x03" + basic_id + aircraft + ground
    radio = struct.pack("<BBHIHH", 0, 0, 12, 8, 2437, 0x00a0)
    if kind == "nan":
        header = b"\xd0\x00\x00\x00\x51\x6f\x9a\x01\x00\x00" + SOURCE * 2 + bytes(2)
        service = b"\x88\x69\x19\x9d\x92\x09\x01\x00\x10" + bytes((1 + len(packed),)) + b"\x00" + packed
        return radio + header + b"\x04\x09\x50\x6f\x9a\x13" + struct.pack("<BH", 3, len(service)) + service
    header = b"\x80\x00\x00\x00" + b"\xff" * 6 + SOURCE * 2 + bytes(2)
    vendor = b"\xfa\x0b\xbc\x0d\x00" + packed
    return radio + header + bytes(12) + bytes((221, len(vendor))) + vendor


def pcap(frames):
    raw = struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 2304, 127)
    for packet in frames:
        raw += struct.pack("<IIII", AT // 1000, 0, len(packet), len(packet)) + packet
    return raw


class DetectorTest(unittest.TestCase):
    def test_beacon_and_nan_coordinates_and_location_types(self):
        channel, source, points = decode(fixture(), AT)
        self.assertEqual((channel, source), (2437, SOURCE))
        self.assertEqual(points["aircraft"]["latitude"], 34.1234567)
        self.assertEqual(points["takeoff"]["longitude"], -118.2398765)
        self.assertNotIn("controller", points)
        channel, source, points = decode(fixture("nan", ground_type=1), AT)
        self.assertEqual((channel, source), (2437, SOURCE))
        self.assertEqual(points["controllerKind"], "dynamic")
        self.assertNotIn("takeoff", points)

    def test_unknown_and_truncated_frames_do_not_lock(self):
        no_rid = fixture().replace(b"\xfa\x0b\xbc\x0d", b"\x00\x00\x00\x00")
        for packet in (no_rid, fixture()[:-5], fixture("nan")[:-2], fixture()[:10]):
            self.assertIsNone(decode(packet, AT)[1])

    def test_only_the_locked_drone_extends_the_hold(self):
        scan = Scan((6, 1, 11), now=0)
        self.assertFalse(scan.advance(2.9))
        self.assertTrue(scan.advance(3))
        self.assertEqual(scan.channel, 1)
        scan.heard(SOURCE, 5)
        scan.heard(b"other", 10)
        self.assertTrue(scan.advance(125))
        self.assertEqual(scan.channel, 11)
        scan.heard(SOURCE, 127)
        scan.heard(SOURCE, 128)
        self.assertFalse(scan.advance(247))
        self.assertTrue(scan.advance(248))

    def test_ground_points_expire_after_contact_while_aircraft_expires_earlier(self):
        tracks = Tracks()
        tracks.observe(SOURCE, AT, decode(fixture(), AT)[2])
        tracks.observe(SOURCE, AT + 1000, decode(fixture("nan", 2), AT + 1000)[2])
        first = tracks.current(AT + 1000)[0]
        self.assertEqual(first["lastSeenAt"], AT + 1000)
        self.assertEqual(first["takeoff"]["observedAt"], AT)
        self.assertEqual(first["controllerKind"], "fixed")
        self.assertNotEqual(first["id"], SOURCE.hex())
        self.assertNotIn("aircraft", tracks.current(AT + 31000)[0])
        self.assertTrue(tracks.current(AT + 330999))
        self.assertEqual(tracks.current(AT + 331000), [])

    def test_fragmented_capture_and_offline_replay(self):
        raw = pcap((fixture(), fixture("nan", 1)))
        stream = PcapReader()
        frames = []
        for octet in raw:
            frames.extend(stream.feed(bytes((octet,))))
        self.assertEqual([stamp for stamp, _ in frames], [AT, AT])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.pcap"
            path.write_bytes(raw)
            with redirect_stdout(io.StringIO()):
                counts = replay(path)
            self.assertEqual((counts["aircraft"], counts["takeoff"], counts["controller"]), (2, 1, 1))
            path.write_bytes(raw[:-1])
            with self.assertRaisesRegex(ValueError, "incomplete"):
                with redirect_stdout(io.StringIO()):
                    replay(path)


if __name__ == "__main__":
    unittest.main()
