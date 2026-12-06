"""Regenerate every conceptual figure under docs/figures (SVG, PNG, PDF)."""

from __future__ import annotations

import device_xsec
import hero
import methodology
import software_integration
import strongarm
import vtrim_exploded


def main() -> None:
    hero.build()
    device_xsec.one("B0", "device/conventional_cfet_xsec", title=device_xsec.TITLES["B0"])
    device_xsec.one("V1", "device/vtrim_cfet_xsec", title=device_xsec.TITLES["V1"])
    device_xsec.comparison()
    vtrim_exploded.build()
    methodology.coupling()
    methodology.vth_mechanism()
    software_integration.build()
    strongarm.build()


if __name__ == "__main__":
    main()
