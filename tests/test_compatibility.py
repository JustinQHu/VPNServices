import unittest

from scripts.check_compatibility import check_compatibility


class CompatibilityTests(unittest.TestCase):
    def test_supported_private_versions_and_build_metadata(self):
        check_compatibility("0.29.8", "v0.29.8+dirty", "1.104.4", "1.106.6", True)
        check_compatibility("0.29.9", "0.29.8", "1.106.6", "1.106.6", True)

    def test_known_handshake_bug_is_blocked(self):
        for target in ("0.27.1", "0.29.7"):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "WireGuard"):
                check_compatibility(target, target, "1.104.4", "1.106.6", True)

    def test_downgrade_and_minor_migration_are_blocked(self):
        with self.assertRaisesRegex(ValueError, "downgrade"):
            check_compatibility("0.29.8", "0.29.9", "1.106.6", "1.106.6", True)
        with self.assertRaisesRegex(ValueError, "manual migration"):
            check_compatibility("0.29.8", "0.28.0", "1.106.6", "1.106.6", True)

    def test_private_versions_are_required_and_have_a_minimum(self):
        cases = (
            ("", "1.106.6"),
            ("1.106.6", ""),
            ("1.79.9", "1.106.6"),
            ("1.106.6", "1.79.9"),
            ("latest", "1.106.6"),
        )
        for runner, vps in cases:
            with self.subTest(runner=runner, vps=vps), self.assertRaises(ValueError):
                check_compatibility("0.29.8", "0.29.8", runner, vps, True)
        check_compatibility("0.29.8", "0.29.8", "1.80.0", "1.80.0", True)

    def test_public_bootstrap_without_tailscale_is_allowed(self):
        check_compatibility("0.29.8", "", "", "", False)
        with self.assertRaisesRegex(ValueError, "existing running"):
            check_compatibility("0.29.8", "", "1.106.6", "1.106.6", True)

    def test_invalid_and_nonstable_versions_are_rejected(self):
        for version in ("latest", "v0.29.8", "0.29", "0.29.8+dirty", "0.29.8-rc1", "0.29.8\nbad"):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "Invalid stable"):
                check_compatibility(version, "0.29.8", "1.106.6", "1.106.6", True)


if __name__ == "__main__":
    unittest.main()
