import argparse
import re
from pathlib import Path


MIN_HEADSCALE = (0, 29, 8)
MIN_TAILSCALE = (1, 80, 0)


def parse_version(value: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:\+[A-Za-z0-9.-]+)?", value)
    if match is None:
        raise ValueError(f"Invalid stable version: {value!r}")
    return int(match[1]), int(match[2]), int(match[3])


def parse_config_version(value: str) -> tuple[int, int, int]:
    if re.fullmatch(r"\d+\.\d+\.\d+", value) is None:
        raise ValueError(f"Invalid stable configured version: {value!r}; use MAJOR.MINOR.PATCH")
    return parse_version(value)


def check_compatibility(
    headscale: str,
    current_headscale: str,
    runner: str,
    vps: str,
    private: bool,
) -> None:
    target = parse_config_version(headscale)
    if target < MIN_HEADSCALE:
        raise ValueError(
            "HEADSCALE_VERSION must be at least 0.29.8: older releases have "
            "a known mixed-version WireGuard handshake issue with Tailscale 1.106+"
        )
    if current_headscale:
        current = parse_version(current_headscale)
        if target < current:
            raise ValueError(
                f"Refusing Headscale downgrade from {current_headscale} to {headscale}; "
                "an older binary must not run against a migrated database"
            )
        if target[:2] != current[:2]:
            raise ValueError(
                "Headscale major/minor upgrades require a stopped-data backup and "
                "sequential manual migration before deployment"
            )
        if private and current < MIN_HEADSCALE:
            raise ValueError("Upgrade running Headscale to at least 0.29.8 using recovery access first")
    elif private:
        raise ValueError("Private deployment requires an existing running Headscale server")

    for name, value in (("Runner Tailscale", runner), ("VPS Tailscale", vps)):
        if not value:
            if private:
                raise ValueError(f"{name} version is required for private deployment")
            continue
        version = parse_config_version(value) if name == "Runner Tailscale" else parse_version(value)
        if version < MIN_TAILSCALE:
            raise ValueError(f"{name} must be at least 1.80.0 for Headscale 0.29.8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Check deployment version compatibility")
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--runner-version", default="")
    parser.add_argument("--private", action="store_true")
    args = parser.parse_args()
    try:
        inventory = {}
        expected = {"HEADSCALE_VERSION", "CURRENT_HEADSCALE_VERSION", "VPS_TAILSCALE_VERSION"}
        for line in args.inventory.read_text().splitlines():
            key, separator, value = line.partition("=")
            if not separator or key not in expected or key in inventory:
                raise ValueError("Invalid VPS version inventory")
            inventory[key] = value
        if inventory.keys() != expected:
            raise ValueError("Incomplete VPS version inventory")
        check_compatibility(
            inventory["HEADSCALE_VERSION"],
            inventory["CURRENT_HEADSCALE_VERSION"],
            args.runner_version,
            inventory["VPS_TAILSCALE_VERSION"],
            args.private,
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"::error::{error}\n")
    print(f"Target Headscale: {inventory['HEADSCALE_VERSION']}")
    print(f"Running Headscale: {inventory['CURRENT_HEADSCALE_VERSION'] or 'new installation'}")
    print(f"Runner Tailscale: {args.runner_version or 'not used'}")
    print(f"VPS Tailscale: {inventory['VPS_TAILSCALE_VERSION'] or 'not installed'}")
    print("Known version compatibility checks passed")


if __name__ == "__main__":
    main()
