"""Active output-route classification (speaker vs headphone/external). The EQ keeps an
independent curve per route; internal speakers get the correction, headphones/external
default to no speaker correction. Pure classifier + an injectable reader for testing."""

import re

_JACK_TYPES = ("Headphones", "Headset")
_PORT = re.compile(r"^(?:\[Out\] )?([^:]+):.*\(type: ([^,]+), priority: (\d+)\b.*?(, not available)?\)$")

_HEADPHONE_HINTS = (
    "headphone",
    "headset",
    "bluetooth",
    "bluez_output",
    "a2dp",
    "usb",
    "hdmi",
    "displayport",
)


def classify_route(name):
    """Map an output device/port description to our route. Defaults to 'speaker' (the
    built-in analog output) when nothing hints at an external device."""
    n = (name or "").lower()
    return "headphone" if any(h in n for h in _HEADPHONE_HINTS) else "speaker"


def route_of_sink(pactl_list_output, sink_name):
    if not sink_name:
        return "speaker"
    in_block = False
    description = ""
    active_port = ""
    for line in (pactl_list_output or "").splitlines():
        s = line.strip()
        if s.startswith("Name:"):
            if in_block:
                break
            in_block = s.split("Name:", 1)[1].strip() == sink_name
        elif in_block and s.startswith("Description:"):
            description = s.split("Description:", 1)[1].strip()
        elif in_block and s.startswith("Active Port:"):
            active_port = s.split("Active Port:", 1)[1].strip()
    if in_block:
        return classify_route(f"{sink_name} {description} {active_port}")
    return "speaker"


def sink_ports(pactl_list_output):
    """Each sink's card, and the type, priority and plugged state of its active port. Outputs that share a card
    (a speaker and its headphone jack) stay listed all the time; only the port says which one can be heard."""
    sinks, current, ports = {}, None, {}
    for line in (pactl_list_output or "").splitlines():
        text = line.strip()
        if text.startswith("Name:"):
            current, ports = {"card": None, "type": None, "priority": 0, "usable": True}, {}
            sinks[text.split("Name:", 1)[1].strip()] = current
        elif current is None:
            continue
        elif text.startswith("device.name = "):
            current["card"] = text.split(" = ", 1)[1].strip('"')
        elif match := _PORT.match(text):
            ports[match[1]] = {"type": match[2], "priority": int(match[3]), "usable": match[4] is None}
        elif text.startswith("Active Port:"):
            current.update(ports.get(text.split("Active Port:", 1)[1].strip().removeprefix("[Out] "), {}))
    return sinks


def sibling_outputs(ports, sink):
    """The other outputs of the same card: its own speaker, then by priority. An output WirePlumber wraps in a
    loopback is only reached through it, or the processing there would be skipped."""
    card = ports.get(sink, {}).get("card")
    siblings = [
        name for name, port in ports.items()
        if card and name != sink and port["card"] == card and f"alsa_loopback_device.{name}" not in ports
    ]
    return sorted(siblings, key=lambda name: (ports[name]["type"] != "Speaker", -ports[name]["priority"]))


def plugged_jack(ports, previous, sink):
    """The headphone jack on the card of ``sink`` that was empty in ``previous`` and now has something in it."""
    return next((
        name for name in sibling_outputs(ports, sink)
        if ports[name]["type"] in _JACK_TYPES and ports[name]["usable"]
        and not previous.get(name, {}).get("usable", True)
    ), None)
