import unittest

from tools.k_probe import assess


def bench_log(*, skip_sample=False, status="ok", end=True):
    body = ["# SPORTTAG_K1,id=0x73,addr=0x6A,odr_hz=480,high_g=32,window_us=2000001",
            "timestamp_us,channel,x_raw,y_raw,z_raw"]
    for n in range(960):
        t = round(n * 1_000_000 / 480) + 100
        body.append(f"{t},A,0,0,2049")
        body.append(f"{t},G,0,0,0")
        if not (skip_sample and n == 10):
            body.append(f"{t},H,0,0,1025")
    if end:
        body.append(f"# END,rows={len(body) - 2},status={status}")
    return "\n".join(body)


class ProbeLogTests(unittest.TestCase):
    def test_expected_timing_and_independent_scales(self):
        result = assess(bench_log())
        self.assertTrue(result["capture_timing_pass"])
        self.assertAlmostEqual(result["channels"]["A"]["axes"][2]["mean"], 1.0, places=3)
        self.assertAlmostEqual(result["channels"]["H"]["axes"][2]["mean"], 1.0, places=2)

    def test_single_gap_fails_even_when_average_rate_is_near_nominal(self):
        result = assess(bench_log(skip_sample=True))
        self.assertFalse(result["capture_timing_pass"])
        self.assertEqual(result["channels"]["H"]["gaps_over_1_8_period"], 1)

    def test_firmware_error_fails_even_with_well_formed_rows(self):
        self.assertFalse(assess(bench_log(status="i2c_error"))["capture_timing_pass"])

    def test_incomplete_capture_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "complete"):
            assess(bench_log(end=False))

    def test_transfer_row_count_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Footer count"):
            assess(bench_log().replace("rows=2880", "rows=2879"))

    def test_variant_and_profile_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid profile"):
            assess(bench_log().replace("id=0x73", "id=0x70"))


if __name__ == "__main__":
    unittest.main()
