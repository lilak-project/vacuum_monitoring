"""This service's answer to LILAK elog: the fields it declares and the values it fills.

The endpoint itself -- the handshake, the five-second budget, why the field
list must stay fixed -- is shared, in `lilak_daq.elog`.
"""

from lilak_daq.elog import HANDSHAKE, Field, body, log, make_router, number, text, value  # noqa: F401

# ── This service's answer ────────────────────────────────────────────────────

from .config import LOG_ROOT                                       # noqa: E402
from .monitor import monitor                                       # noqa: E402
from .units import convert                                         # noqa: E402

#: What the elog log format holds. Fixed, however many gauges are open.
#:
#: The PRIMARY gauge's pressure is the graphable number and every open device is
#: listed in the body. One field per gauge would tie the log format to which
#: cable is plugged in today -- see the module docstring.
LOG_FIELDS = [
    number("pressure", "Vacuum level", "mbar"),
    text("gauge", "Gauge"),
    text("log_file", "Log file"),
    body("Every open device"),
]

#: The unit the `pressure` field is declared in, so the number always means the
#: same thing no matter which unit the gauge is being displayed in.
UNIT = "mbar"


def _pressure(device: dict) -> float | None:
    """The device's first real pressure reading, converted to mbar.

    A temperature probe (the LS218s share this service) has no vacuum level, so
    it is skipped rather than reported as one.
    """
    if device.get("measure") != "pressure":
        return None
    for channel in device.get("channels", []):
        if channel.get("value") is not None:
            return convert(channel["value"], channel.get("unit") or "", UNIT, "pressure")
    return None


def _primary(devices: list[dict]) -> dict | None:
    """The gauge this service is really about: the first open one reading pressure.

    Falls back to any pressure device, so a gauge that is open but has not
    answered yet reports itself with a null reading rather than vanishing.
    """
    pressure_devices = [d for d in devices if d.get("measure") == "pressure"]
    reading = [d for d in pressure_devices if _pressure(d) is not None and d.get("status") == "open"]
    return (reading or pressure_devices or [None])[0]


async def read(envelope: dict) -> dict:
    """The latest readings. Never touches a serial port: the monitor polls on
    its own and this hands back the value it already holds."""
    devices = monitor.snapshots()
    primary = _primary(devices)

    lines = []
    for device in devices:
        shown = "—"
        for channel in device.get("channels", []):
            if channel.get("value") is not None:
                shown = f"{channel['value']:.4g} {channel.get('unit') or ''}".strip()
                break
        lines.append(f"{device['name']:<18} {device.get('measure',''):<12} "
                     f"{device['status']:<8} {shown}")
    if not lines:
        lines.append("No device is open.")

    return {
        "pressure": value(_pressure(primary) if primary else None),
        "gauge": primary["name"] if primary else "",
        "log_file": (primary or {}).get("log_path") or "",
        "body": "\n".join(lines),
    }


router = make_router(
    service_name="Vacuum Monitoring",
    description="Vacuum gauge readout — the current level and the CSV it is being logged to.",
    log_fields=LOG_FIELDS,
    read=read,
    directory=str(LOG_ROOT),
)
