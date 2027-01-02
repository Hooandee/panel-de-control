import asyncio
import json
import os
import stat
import threading
import types
from pathlib import Path

import pytest

import audio.pipewire as pipewire

from audio.pipewire import (
    PipeWireEq,
    _MAX_ENTRY_BYTES,
    _configured_default_sink,
    _linked_downstream,
    _link_reaches,
    _relevant_links,
    choose_downstream,
    pick_downstream,
)

_SINKS = (
    "45\teffect_input.pdc_eq\tPipeWire\ts16le 2ch 48000Hz\tRUNNING\n"
    "61\talsa_loopback_device.alsa_output.pci-0000_c2_00.6.analog-stereo\tPipeWire\t...\tIDLE\n"
)


def test_pick_downstream_skips_our_sink():
    assert pick_downstream(_SINKS, "effect_input.pdc_eq") == (
        "alsa_loopback_device.alsa_output.pci-0000_c2_00.6.analog-stereo"
    )


def test_pick_downstream_none_when_only_ours():
    only_ours = "45\teffect_input.pdc_eq\tPipeWire\ts16le 2ch\tRUNNING\n"
    assert pick_downstream(only_ours, "effect_input.pdc_eq") is None


def test_pick_downstream_empty():
    assert pick_downstream("", "effect_input.pdc_eq") is None
    assert pick_downstream(None, "effect_input.pdc_eq") is None


_MULTI_SINKS = (
    "45\teffect_input.pdc_eq\tPipeWire\ts16le 2ch\tRUNNING\n"
    "73\talsa_loopback_device.HiFi__HDMI3__sink\tPipeWire\t...\tSUSPENDED\n"
    "79\talsa_loopback_device.HiFi__Speaker__sink\tPipeWire\t...\tIDLE\n"
)


def test_pick_downstream_prefers_analog_over_hdmi():
    assert pick_downstream(_MULTI_SINKS, "effect_input.pdc_eq").endswith("Speaker__sink")


def test_pick_downstream_falls_back_to_first_when_all_digital():
    only_hdmi = "73\talsa_loopback_device.HiFi__HDMI3__sink\tPipeWire\t...\tSUSPENDED\n"
    assert pick_downstream(only_hdmi, "x").endswith("HDMI3__sink")


_DECK_SHORT = (
    "60\talsa_output.HiFi__Speaker__sink\tPipeWire\ts16le 2ch\tIDLE\n"
    "61\talsa_output.HiFi__Headphones__sink\tPipeWire\ts16le 2ch\tRUNNING\n"
)


def test_choose_downstream_prefers_the_active_default():
    assert (
        choose_downstream("alsa_output.HiFi__Headphones__sink", _DECK_SHORT, "X EQ")
        == "alsa_output.HiFi__Headphones__sink"
    )


def test_choose_downstream_falls_back_to_the_running_sink_when_default_is_our_eq():
    assert choose_downstream("X EQ", _DECK_SHORT, "X EQ").endswith("Headphones__sink")


def test_pick_downstream_prefers_running_analog():
    assert pick_downstream(_DECK_SHORT, "X EQ").endswith("Headphones__sink")


def test_choose_downstream_honors_a_selected_digital_default():
    short = (
        "73\talsa_output.HiFi__HDMI1__sink\tPipeWire\t...\tSUSPENDED\n"
        "79\talsa_output.HiFi__Speaker__sink\tPipeWire\t...\tIDLE\n"
    )
    assert choose_downstream("alsa_output.HiFi__HDMI1__sink", short, "X EQ").endswith("HDMI1__sink")


def test_pick_downstream_prefers_running_hdmi_over_idle_speaker():
    short = (
        "73\talsa_output.HiFi__HDMI1__sink\tPipeWire\t...\tRUNNING\n"
        "79\talsa_output.HiFi__Speaker__sink\tPipeWire\t...\tIDLE\n"
    )

    assert pick_downstream(short, "X EQ").endswith("HDMI1__sink")


def test_choose_downstream_ignores_a_stale_missing_default():
    assert (
        choose_downstream("alsa_output.missing", _DECK_SHORT, "X EQ")
        == "alsa_output.HiFi__Headphones__sink"
    )


def test_choose_downstream_retains_confirmed_idle_target_while_eq_is_default():
    short = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert (
        choose_downstream("X EQ", short, "X EQ", preferred="bluez_output.headset")
        == "bluez_output.headset"
    )


def test_choose_downstream_prefers_the_current_link_over_the_previous_target():
    short = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert (
        choose_downstream(
            "X EQ",
            short,
            "X EQ",
            preferred="alsa_speaker",
            linked="alsa_output.hdmi",
        )
        == "alsa_output.hdmi"
    )


def test_choose_downstream_prefers_a_new_configured_default_while_eq_is_default():
    short = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert (
        choose_downstream(
            "X EQ",
            short,
            "X EQ",
            preferred="alsa_speaker",
            linked="alsa_speaker",
            configured="alsa_output.hdmi",
            configured_changed=True,
        )
        == "alsa_output.hdmi"
    )


def test_choose_downstream_uses_configured_default_when_recovering_an_existing_eq():
    short = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert (
        choose_downstream(
            "X EQ",
            short,
            "X EQ",
            linked="alsa_speaker",
            configured="alsa_output.hdmi",
        )
        == "alsa_output.hdmi"
    )


def test_choose_downstream_honors_a_manual_link_move_when_configured_default_is_unchanged():
    short = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert (
        choose_downstream(
            "X EQ",
            short,
            "X EQ",
            preferred="alsa_speaker",
            linked="bluez_output.headset",
            configured="alsa_speaker",
        )
        == "bluez_output.headset"
    )


def test_choose_downstream_keeps_confirmed_link_when_configured_default_is_stale():
    short = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert (
        choose_downstream(
            "X EQ",
            short,
            "X EQ",
            preferred="bluez_output.headset",
            linked="bluez_output.headset",
            configured="alsa_speaker",
            configured_changed=False,
        )
        == "bluez_output.headset"
    )


def test_configured_default_sink_parses_wireplumber_metadata():
    metadata = """Found \"default\" metadata 41
update: id:0 key:'default.configured.audio.sink' value:'{ \"name\": \"alsa_output.hdmi\" }' type:'Spa:String:JSON'
update: id:0 key:'default.audio.sink' value:'{\"name\":\"X EQ\"}' type:'Spa:String:JSON'
"""

    assert _configured_default_sink(metadata) == "alsa_output.hdmi"
    assert _configured_default_sink("") is None


def test_link_readback_requires_exact_node_names():
    links = (
        "effect_output.pdc_eq:output_FL\n"
        "  |-> alsa_output.hdmi-stereo-extra1:playback_FL\n"
        "effect_output.pdc_eq:output_FR\n"
        "  |-> alsa_output.hdmi-stereo-extra1:playback_FR\n"
    )

    assert not _link_reaches(
        links,
        "effect_output.pdc_eq",
        "alsa_output.hdmi-stereo",
    )
    assert _linked_downstream(
        links,
        "effect_output.pdc_eq",
        ["alsa_output.hdmi-stereo", "alsa_output.hdmi-stereo-extra1"],
    ) == "alsa_output.hdmi-stereo-extra1"


def test_split_eq_channels_do_not_confirm_either_destination():
    links = (
        "effect_output.pdc_eq:output_FL\n  |-> GO S EQ:playback_FL\n"
        "effect_output.pdc_eq:output_FR\n  |-> alsa_speaker:playback_FR\n"
    )
    assert not _link_reaches(links, "effect_output.pdc_eq", "GO S EQ")
    assert not _link_reaches(links, "effect_output.pdc_eq", "alsa_speaker")


def test_a_recorder_tapping_the_eq_does_not_hide_its_destination():
    links = (
        "effect_output.pdc_eq:output_FL\n  |-> alsa_speaker:playback_FL\n  |-> recorder:input_FL\n"
        "effect_output.pdc_eq:output_FR\n  |-> alsa_speaker:playback_FR\n  |-> recorder:input_FR\n"
    )
    assert _link_reaches(links, "effect_output.pdc_eq", "alsa_speaker")
    assert _linked_downstream(links, "effect_output.pdc_eq", ["alsa_speaker"]) == "alsa_speaker"


def test_missing_right_eq_channel_does_not_confirm_stereo():
    links = "effect_output.pdc_eq:output_FL\n  |-> GO S EQ:playback_FL\n"
    assert not _link_reaches(links, "effect_output.pdc_eq", "GO S EQ")

class _FakeRunner:
    def __init__(self, downstream_vol="40%"):
        self.calls = []
        if isinstance(downstream_vol, dict):
            self._volumes = dict(downstream_vol)
            self._vol = next(iter(self._volumes.values()), "40%")
        else:
            self._volumes = {}
            self._vol = downstream_vol
        self._volume_channels = {}
        self._mutes = {}
        self._default = "alsa_speaker"
        self._link_target = "alsa_speaker"
        self._configured_target = None
        self._configured_default = None
        self._sinks = "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        self._service_generation = 1
        self._conf_path = None
        self._keep_eq_on_restart = False

    def __call__(self, argv, timeout=8):
        self.calls.append(argv)
        s = " ".join(argv)
        if "get-default-sink" in s:
            return self._default
        if argv[:2] == ["pactl", "set-default-sink"]:
            self._default = argv[2]
            self._configured_default = argv[2]
            return ""
        if argv[:2] == ["pactl", "set-sink-volume"]:
            values = [value for value in argv[3:] if value.endswith("%")]
            if values:
                self._volumes[argv[2]] = values[0]
                self._volume_channels[argv[2]] = tuple(values)
            return ""
        if argv[:2] == ["pactl", "set-sink-mute"]:
            self._mutes[argv[2]] = argv[3] in ("1", "yes", "true")
            return ""
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            self._service_generation += 1
            if self._configured_target:
                self._link_target = self._configured_target
            elif not self._default.endswith(" EQ"):
                self._link_target = self._default
            if (
                self._conf_path
                and not Path(self._conf_path).exists()
                and not self._keep_eq_on_restart
            ):
                self._sinks = "\n".join(
                    line for line in self._sinks.splitlines() if "\tX EQ\t" not in line
                )
                if self._sinks:
                    self._sinks += "\n"
            return ""
        if argv == ["systemctl", "--user", "is-active", "filter-chain.service"]:
            return "active"
        if argv == [
            "systemctl",
            "--user",
            "show",
            "filter-chain.service",
            "--property=InvocationID",
            "--property=MainPID",
            "--value",
        ]:
            return f"inv-{self._service_generation}\n{1000 + self._service_generation}"
        if argv == ["pw-link", "-l"]:
            return (
                "effect_output.pdc_eq:output_FL\n"
                f"  |-> {self._link_target}:playback_FL\n"
                "effect_output.pdc_eq:output_FR\n"
                f"  |-> {self._link_target}:playback_FR\n"
            )
        if argv == ["pw-metadata", "-n", "default"]:
            if self._configured_default:
                return (
                    "update: id:0 key:'default.configured.audio.sink' "
                    f"value:'{{ \"name\": \"{self._configured_default}\" }}' "
                    "type:'Spa:String:JSON'"
                )
            return ""
        if argv[:5] == [
            "pw-metadata",
            "-n",
            "default",
            "0",
            "default.audio.sink",
        ]:
            self._default = json.loads(argv[5])["name"]
            return ""
        if "list" in s and "sinks" in s:
            return self._sinks
        if "get-sink-volume" in s:
            sink = argv[-1]
            values = self._volume_channels.get(sink)
            if values:
                return "Volume: " + " ".join(
                    f"channel-{index}: 26214 / {value} / ..."
                    for index, value in enumerate(values)
                )
            volume = self._volumes.get(sink, self._vol)
            return f"Volume: front-left: 26214 / {volume} / ..."
        if "get-sink-mute" in s:
            return "Mute: yes" if self._mutes.get(argv[-1], False) else "Mute: no"
        return ""

    def volume_sets(self, sink):
        return [c for c in self.calls
                if c[:2] == ["pactl", "set-sink-volume"] and c[2] == sink]


def _make_eq(tmp_path, fake, conf_exists):
    eq = PipeWireEq(runner=fake, name="X")
    eq._session = (os.getuid(), f"/run/user/{os.getuid()}", "deck")
    conf = tmp_path / "pdc-eq.conf"
    if conf_exists:
        conf.write_text("x")
    eq._conf_path = lambda: str(conf)
    fake._conf_path = str(conf)
    eq.is_supported = lambda: True
    eq._sleep = lambda _delay: None
    def write_conf(*args, **kwargs):
        fake._configured_target = kwargs.get("downstream") or args[-1]
        conf.write_text("x")
        return True

    eq._write_conf = write_conf
    return eq


class _JackRunner(_FakeRunner):
    """A card whose speaker, headphone jack and HDMI output are separate sinks that never go away."""

    def __init__(self):
        super().__init__()
        self.port_name, self.readable = "[Out] {}", True
        self.usable = {"alsa_speaker": None, "alsa_jack": False, "alsa_hdmi": False}
        self._sinks = "".join(f"{i}\t{name}\tPipeWire\t...\tIDLE\n" for i, name in enumerate(self.usable))

    def __call__(self, argv, timeout=8):
        if argv != ["pactl", "list", "sinks"]:
            return super().__call__(argv, timeout)
        if not self.readable:
            return ""
        ports = {"alsa_speaker": ("Speaker", 100), "alsa_jack": ("Headphones", 200), "alsa_hdmi": ("HDMI", 300)}
        states = {None: "availability unknown", True: "availability group: Jack, available",
                  False: "availability group: Jack, not available"}
        return "".join(
            f"Sink #1\n\tName: {name}\n\tProperties:\n\t\tdevice.name = \"alsa_card.internal\"\n\tPorts:\n"
            f"\t\t{self.port_name.format(kind)}: {kind} (type: {kind}, priority: {priority}, latency offset: 0 usec, {states[self.usable[name]]})\n"
            f"\tActive Port: {self.port_name.format(kind)}\n"
            for name, (kind, priority) in ports.items()
        )


def _jack_eq(tmp_path, port_name="[Out] {}"):
    fake = _JackRunner()
    fake.port_name = port_name
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    assert fake._link_target == "alsa_speaker"
    return fake, eq


@pytest.mark.parametrize("port_name", ["[Out] {}", "analog-output-{}"])
def test_the_eq_follows_the_headphone_jack_in_and_out(tmp_path, port_name):
    fake, eq = _jack_eq(tmp_path, port_name)

    fake.usable["alsa_jack"] = True
    assert eq.current_route() == "headphone"
    assert eq.ensure_sink([0] * 10) is True
    assert fake._link_target == "alsa_jack"

    fake.usable["alsa_jack"] = False
    assert eq.current_route() == "speaker"
    assert eq.ensure_sink([0] * 10) is True
    assert fake._link_target == "alsa_speaker"


def test_an_emptied_jack_gives_the_sound_back_to_the_output_used_before_it(tmp_path):
    fake, eq = _jack_eq(tmp_path)
    fake.usable["alsa_hdmi"] = True
    for output in ("alsa_hdmi", "alsa_jack"):
        fake.usable[output] = True
        fake("pactl set-default-sink".split() + [output])
        assert eq.ensure_sink([0] * 10) is True
        assert fake._link_target == output

    fake.usable["alsa_jack"] = False
    assert eq._downstream_sink() == "alsa_hdmi"

    fake.usable["alsa_hdmi"] = False
    assert eq._downstream_sink() == "alsa_speaker"


@pytest.mark.parametrize("hdmi", [True, False])
def test_an_empty_jack_gives_way_to_the_speaker_after_a_restart(tmp_path, hdmi):
    fake, eq = _jack_eq(tmp_path)
    fake.usable["alsa_hdmi"] = hdmi
    fake._link_target = "alsa_jack"
    eq._reset_runtime()

    assert eq._downstream_sink() == "alsa_speaker"


def test_a_jack_plugged_during_a_failed_read_is_still_followed(tmp_path):
    fake, eq = _jack_eq(tmp_path)
    fake.usable["alsa_jack"], fake.readable = True, False
    assert eq._downstream_sink() == "alsa_speaker"

    fake.readable = True
    assert eq._downstream_sink() == "alsa_jack"


def test_a_jack_does_not_replace_an_output_just_chosen_unless_it_is_gone(tmp_path):
    fake, eq = _jack_eq(tmp_path)
    fake.usable.update(alsa_hdmi=True, alsa_jack=True)
    fake("pactl set-default-sink alsa_hdmi".split())
    assert eq._downstream_sink() == "alsa_hdmi"
    fake._default = fake._configured_default = "X EQ"
    assert eq._downstream_sink() == "alsa_hdmi"

    fake.usable.update(alsa_hdmi=False, alsa_jack=False)
    assert eq._downstream_sink() == "alsa_speaker"
    fake.usable["alsa_jack"] = True
    assert eq._downstream_sink() == "alsa_jack"


@pytest.mark.parametrize("restarted", [False, True])
def test_turning_the_eq_off_after_unplugging_leaves_sound_and_the_jack_as_it_was(tmp_path, restarted):
    fake, eq = _jack_eq(tmp_path)
    fake._volumes["alsa_jack"] = "40%"
    fake.usable["alsa_jack"] = True
    assert eq.ensure_sink([0] * 10) is True
    assert fake._volumes["alsa_jack"] == "100%"

    fake.usable["alsa_jack"] = False
    if restarted:
        eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.teardown() is True
    assert fake._default == "alsa_speaker"
    assert fake._volumes["alsa_jack"] == "40%"


@pytest.mark.parametrize("recorded", [True, False])
def test_an_unreadable_eq_volume_never_turns_the_speaker_all_the_way_up(tmp_path, recorded):
    fake, eq = _jack_eq(tmp_path)
    fake._volumes["alsa_jack"] = "40%"
    fake.usable["alsa_jack"] = True
    assert eq.ensure_sink([0] * 10) is True
    fake.usable["alsa_jack"] = False
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    if not recorded:
        Path(eq._pending_path()).write_text("{")
    chosen, fake._volume_channels["X EQ"] = fake._volume_channels["X EQ"], ("unreadable",)
    fake.calls.clear()

    assert eq.teardown() is recorded
    assert ["pactl", "set-sink-volume", "alsa_speaker", "100%"] not in fake.calls
    if recorded:
        assert fake._default == "alsa_speaker" and fake._volumes["alsa_speaker"] == "40%"
        return
    assert fake._default == "X EQ"
    fake._volume_channels["X EQ"] = chosen
    eq._clear_retry()
    assert eq.teardown() is True
    assert fake._default == "alsa_speaker" and fake._volumes["alsa_speaker"] == "40%"


def test_an_output_plugged_outside_the_jack_does_not_take_the_eq(tmp_path):
    fake, eq = _jack_eq(tmp_path)
    fake.usable["alsa_hdmi"] = True

    assert eq._downstream_sink() == "alsa_speaker"


def test_an_empty_jack_is_kept_when_no_other_output_of_the_card_can_be_heard(tmp_path):
    fake, eq = _jack_eq(tmp_path)
    fake._link_target = "alsa_jack"
    fake.usable["alsa_speaker"] = False
    eq._reset_runtime()

    assert eq._downstream_sink() == "alsa_jack"


def test_ensure_sink_first_enable_carries_downstream_volume(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    assert fake.volume_sets("X EQ") == [
        ["pactl", "set-sink-volume", "X EQ", "100%"],
        ["pactl", "set-sink-volume", "X EQ", "40%"],
    ]
    assert ["pactl", "set-sink-volume", "alsa_speaker", "100%"] in fake.calls


def test_first_enable_stages_unity_before_switching_the_default(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None

    assert eq.ensure_sink([0] * 10) is True

    stage = fake.calls.index(["pactl", "set-sink-volume", "X EQ", "100%"])
    switch = fake.calls.index(["pactl", "set-default-sink", "X EQ"])
    commit = fake.calls.index(["pactl", "set-sink-volume", "X EQ", "40%"])
    pin = fake.calls.index(["pactl", "set-sink-volume", "alsa_speaker", "100%"])
    assert stage < switch < commit < pin


def test_first_enable_without_volume_readback_stays_on_the_physical_sink(tmp_path):
    fake = _FakeRunner(downstream_vol="")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None

    assert eq.ensure_sink([0] * 10) is False
    assert fake._default == "alsa_speaker"
    assert fake.volume_sets("alsa_speaker") == []
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "downstream_volume_missing",
        "downstream": "alsa_speaker",
    }


def test_first_enable_requires_unity_stage_readback(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    run = eq._runner

    def ignore_unity_stage(argv, timeout=8):
        if argv == ["pactl", "set-sink-volume", "X EQ", "100%"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = ignore_unity_stage

    assert eq.ensure_sink([0] * 10) is False
    assert fake._default == "alsa_speaker"
    assert fake.volume_sets("alsa_speaker") == [
        ["pactl", "set-sink-volume", "alsa_speaker", "40%"],
    ]
    assert eq.apply_diagnostics()["reason"] == "eq_volume_stage_not_confirmed"


def test_first_enable_requires_eq_volume_commit_readback(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    run = eq._runner

    def ignore_eq_commit(argv, timeout=8):
        if argv == ["pactl", "set-sink-volume", "X EQ", "40%"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = ignore_eq_commit

    assert eq.ensure_sink([0] * 10) is False
    assert fake._default == "alsa_speaker"
    assert fake._volumes["alsa_speaker"] == "40%"
    assert eq.apply_diagnostics()["reason"] == "eq_volume_commit_not_confirmed"


def test_first_enable_requires_physical_pin_readback(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    run = eq._runner

    def ignore_physical_pin(argv, timeout=8):
        if argv == ["pactl", "set-sink-volume", "alsa_speaker", "100%"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = ignore_physical_pin

    assert eq.ensure_sink([0] * 10) is False
    assert fake._default == "alsa_speaker"
    assert fake._volumes["alsa_speaker"] == "40%"
    assert eq.apply_diagnostics()["reason"] == "downstream_volume_pin_not_confirmed"


def test_default_reversion_after_physical_pin_rolls_back_without_publishing(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    run = eq._runner

    def revert_after_pin(argv, timeout=8):
        result = run(argv, timeout)
        if argv == ["pactl", "set-sink-volume", "alsa_speaker", "100%"]:
            fake._default = "alsa_speaker"
            fake._configured_default = "alsa_speaker"
        return result

    eq._runner = revert_after_pin

    assert eq.ensure_sink([0] * 10) is False
    assert fake._default == "alsa_speaker"
    assert fake._volumes["alsa_speaker"] == "40%"
    assert eq.is_active() is False
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "post_pin_route_not_confirmed",
        "downstream": "alsa_speaker",
        "current": "alsa_speaker",
        "rollback_confirmed": True,
    }


def test_mute_ownership_moves_to_eq_and_back_to_the_physical_sink(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    fake._mutes["alsa_speaker"] = True
    eq = _make_eq(tmp_path, fake, conf_exists=False)

    assert eq.ensure_sink([0] * 10) is True
    assert fake._mutes["X EQ"] is True
    assert fake._mutes["alsa_speaker"] is False

    fake._mutes["X EQ"] = False
    assert eq.teardown() is True
    assert fake._mutes["alsa_speaker"] is False


def test_mute_selected_while_eq_is_active_survives_teardown(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._mutes["X EQ"] = True

    assert eq.teardown() is True
    assert fake._mutes["alsa_speaker"] is True


def test_volume_selected_while_eq_is_active_survives_teardown(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake(["pactl", "set-sink-volume", "X EQ", "55%"])

    assert eq.teardown() is True
    assert fake._volumes["alsa_speaker"] == "55%"


def test_hotplug_during_default_confirmation_aborts_before_volume_commit(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    set_default = eq._set_default_confirmed

    def confirm_then_hotplug(sink, expected_downstream=None):
        confirmed = set_default(sink, expected_downstream)
        if sink == "X EQ":
            fake._default = "X EQ"
            fake._link_target = "bluez_output.headset"
            fake._sinks = (
                "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
                "3\tX EQ\tPipeWire\t...\tRUNNING\n"
            )
        return confirmed

    eq._set_default_confirmed = confirm_then_hotplug

    assert eq.ensure_sink([0] * 10) is False
    assert fake._default == "bluez_output.headset"
    assert ["pactl", "set-sink-volume", "alsa_speaker", "100%"] not in fake.calls
    assert ["pactl", "set-sink-volume", "bluez_output.headset", "100%"] not in fake.calls
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "downstream_changed_during_default",
            "downstream": "alsa_speaker",
            "current": "bluez_output.headset",
            "bypass_confirmed": True,
            "rollback_confirmed": False,
        }
    assert eq._route_state()["pending_restores"][0]["sink"] == "alsa_speaker"


def test_pactl_handoff_restores_physical_configured_default_on_teardown(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    fake._configured_default = "alsa_speaker"
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    run = eq._runner
    transient = {"pending": False}

    def model_configured_default(argv, timeout=8):
        result = run(argv, timeout)
        if argv[:5] == [
            "pw-metadata",
            "-n",
            "default",
            "0",
            "default.audio.sink",
        ]:
            transient["pending"] = True
        elif argv == ["pactl", "get-default-sink"] and transient["pending"]:
            transient["pending"] = False
            fake._default = "alsa_speaker"
        elif argv[:2] == ["pactl", "set-default-sink"]:
            fake._configured_default = argv[2]
        return result

    eq._runner = model_configured_default

    assert eq.ensure_sink([0] * 10) is True
    assert fake._configured_default == "X EQ"
    assert eq.teardown() is True
    assert fake._default == "alsa_speaker"
    assert fake._configured_default == "alsa_speaker"


def test_pactl_fallback_handoff_restores_the_latest_physical_intent(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    fake._configured_default = "alsa_speaker"
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    run = eq._runner
    transient = {"pending": False}

    def model_configured_default(argv, timeout=8):
        result = run(argv, timeout)
        if argv[:5] == [
            "pw-metadata",
            "-n",
            "default",
            "0",
            "default.audio.sink",
        ]:
            transient["pending"] = True
        elif argv == ["pactl", "get-default-sink"] and transient["pending"]:
            transient["pending"] = False
            fake._default = "alsa_speaker"
        elif argv[:2] == ["pactl", "set-default-sink"]:
            fake._configured_default = argv[2]
        return result

    eq._runner = model_configured_default
    assert eq.ensure_sink([0] * 10) is True

    fake._default = "bluez_output.headset"
    fake._configured_default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    assert eq.ensure_sink([0] * 10) is True
    assert eq._active_downstream == "bluez_output.headset"
    assert fake._configured_default == "X EQ"

    assert eq.teardown() is True
    assert fake._default == "bluez_output.headset"
    assert fake._configured_default == "bluez_output.headset"


def test_empty_default_readback_aborts_before_physical_volume_pin(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    run = eq._runner
    probing = {"active": False}

    def lose_default_readback(argv, timeout=8):
        result = run(argv, timeout)
        if argv == ["pactl", "set-default-sink", "X EQ"]:
            probing["active"] = True
        if argv == ["pactl", "get-default-sink"] and probing["active"]:
            return ""
        return result

    eq._runner = lose_default_readback

    assert eq.ensure_sink([0] * 10) is False
    assert fake.calls.count(["pactl", "set-default-sink", "X EQ"]) == 1
    assert fake.volume_sets("alsa_speaker") == []


def test_route_change_during_default_confirmation_is_not_overridden(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    fake._configured_default = "alsa_speaker"
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    run = eq._runner
    probing = {"reads": 0}

    def select_headset_during_probe(argv, timeout=8):
        result = run(argv, timeout)
        if argv == ["pactl", "get-default-sink"] and fake._default == "X EQ":
            probing["reads"] += 1
            if probing["reads"] == 2:
                fake._default = "bluez_output.headset"
                fake._configured_default = "bluez_output.headset"
                fake._link_target = "bluez_output.headset"
                fake._sinks = (
                    "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
                    "3\tX EQ\tPipeWire\t...\tRUNNING\n"
                )
        return result

    eq._runner = select_headset_during_probe

    assert eq.ensure_sink([0] * 10) is False
    assert fake._default == "bluez_output.headset"
    assert fake.calls.count(["pactl", "set-default-sink", "X EQ"]) == 1
    assert fake.volume_sets("alsa_speaker") == []
    assert fake.volume_sets("bluez_output.headset") == []


def test_first_enable_rolls_back_when_all_eq_default_writes_are_transient(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    run = eq._runner
    transient = {"pending": False}

    def revert_eq_default(argv, timeout=8):
        result = run(argv, timeout)
        if (
            argv[:5]
            == ["pw-metadata", "-n", "default", "0", "default.audio.sink"]
            or argv == ["pactl", "set-default-sink", "X EQ"]
        ):
            transient["pending"] = True
        elif argv == ["pactl", "get-default-sink"] and transient["pending"]:
            transient["pending"] = False
            fake._default = "alsa_speaker"
        return result

    eq._runner = revert_eq_default

    assert eq.ensure_sink([0] * 10) is False
    assert fake._default == "alsa_speaker"
    assert ["pactl", "set-sink-volume", "alsa_speaker", "100%"] not in fake.calls
    assert Path(eq._conf_path()).exists()
    assert eq._route_state()["phase"] == "prepared"
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "default_sink_not_confirmed",
        "downstream": "alsa_speaker",
        "bypass_confirmed": True,
        "current": "alsa_speaker",
    }


def test_first_enable_creates_a_missing_pipewire_config_directory(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    conf = tmp_path / "missing" / "filter-chain.conf.d" / "pdc-eq.conf"
    eq._conf_path = lambda: str(conf)
    fake._conf_path = str(conf)
    eq._write_conf = PipeWireEq._write_conf.__get__(eq, PipeWireEq)

    assert eq.ensure_sink([0] * 10) is True
    assert conf.exists()
    assert json.loads(Path(f"{conf}.first-enable-pending").read_text()) == {
        "sink": "alsa_speaker",
        "volume": "40%",
        "phase": "active",
        "muted": False,
        "physical_volumes": ["40%"],
        "physical_muted": False,
        "pending_restores": [],
    }


def test_volume_marker_refuses_to_follow_a_symlink(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    victim = tmp_path / "victim"
    victim.write_text("unchanged")
    marker = Path(eq._pending_path())
    marker.symlink_to(victim)
    eq._first_enable_downstream = "alsa_speaker"
    eq._first_enable_volume = "40%"
    eq._first_enable_volumes = ("40%",)
    eq._first_enable_mute = False

    assert eq._persist_first_enable_pending() is False
    assert victim.read_text() == "unchanged"
    assert marker.is_symlink()


def test_config_refuses_to_replace_a_symlink(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    victim = tmp_path / "victim"
    victim.write_text("unchanged")
    conf = Path(eq._conf_path())
    conf.symlink_to(victim)
    eq._write_conf = PipeWireEq._write_conf.__get__(eq, PipeWireEq)

    assert eq._write_conf([0] * 10, 0, False, "alsa_speaker") is False
    assert victim.read_text() == "unchanged"
    assert conf.is_symlink()


def test_config_ignores_the_old_deterministic_pending_symlink(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    victim = tmp_path / "victim"
    victim.write_text("unchanged")
    legacy_pending = Path(f"{eq._conf_path()}.pending")
    legacy_pending.symlink_to(victim)
    eq._write_conf = PipeWireEq._write_conf.__get__(eq, PipeWireEq)

    assert eq._write_conf([0] * 10, 0, False, "alsa_speaker") is True
    assert victim.read_text() == "unchanged"
    assert legacy_pending.is_symlink()


def test_config_refuses_to_traverse_a_symlinked_parent(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    real_parent = tmp_path / "real"
    real_parent.mkdir()
    linked_parent = tmp_path / "linked"
    linked_parent.symlink_to(real_parent, target_is_directory=True)
    conf = linked_parent / "pdc-eq.conf"
    eq._conf_path = lambda: str(conf)
    eq._write_conf = PipeWireEq._write_conf.__get__(eq, PipeWireEq)

    assert eq._write_conf([0] * 10, 0, False, "alsa_speaker") is False
    assert not (real_parent / "pdc-eq.conf").exists()


def test_secure_remove_does_not_confirm_through_a_symlinked_parent(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    real_parent = tmp_path / "real-remove"
    real_parent.mkdir()
    entry = real_parent / "marker"
    entry.write_text("keep")
    linked_parent = tmp_path / "linked-remove"
    linked_parent.symlink_to(real_parent, target_is_directory=True)

    assert eq._remove_entry(str(linked_parent / "marker")) is False
    assert entry.read_text() == "keep"


def test_missing_parent_confirms_pending_marker_absence(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._conf_path = lambda: str(tmp_path / "missing" / "pdc-eq.conf")

    assert eq._clear_first_enable_pending() is True


def test_secure_entry_io_rejects_oversized_files(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    oversized = tmp_path / "oversized"
    oversized.write_bytes(b"x" * (_MAX_ENTRY_BYTES + 1))

    assert eq._read_entry(str(oversized)) is None
    assert eq._write_entry(str(tmp_path / "new"), "x" * (_MAX_ENTRY_BYTES + 1)) is False
    assert not (tmp_path / "new").exists()


def test_secure_read_rejects_a_fifo_without_blocking(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)

    assert eq._read_entry(str(fifo)) is None


def test_config_and_volume_marker_are_private_to_the_session_user(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._first_enable_downstream = "alsa_speaker"
    eq._first_enable_volume = "40%"
    eq._first_enable_volumes = ("40%",)
    eq._first_enable_mute = False

    assert eq._persist_first_enable_pending() is True
    assert stat.S_IMODE(os.stat(eq._pending_path()).st_mode) == 0o600

    eq._write_conf = PipeWireEq._write_conf.__get__(eq, PipeWireEq)
    assert eq._write_conf([0] * 10, 0, False, "alsa_speaker") is True
    assert stat.S_IMODE(os.stat(eq._conf_path()).st_mode) == 0o600


def test_secure_write_refuses_to_publish_with_the_wrong_owner(tmp_path, monkeypatch):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)

    def reject_chown(_fd, _uid, _gid):
        raise OSError("ownership unsupported")

    class WrongOwner:
        st_uid = os.getuid() + 1

    target = tmp_path / "wrong-owner"
    # Restore fstat before pytest inspects its output-capture file descriptors.
    with monkeypatch.context() as patch:
        patch.setattr(os, "fchown", reject_chown)
        patch.setattr(os, "fstat", lambda _fd: WrongOwner())
        written = eq._write_entry(str(target), "data")

    assert written is False
    assert not target.exists()


def test_trusted_home_alias_is_resolved_before_secure_directory_walk(
    tmp_path, monkeypatch
):
    real_home = tmp_path / "var-home" / "deck"
    real_home.mkdir(parents=True)
    home_alias = tmp_path / "home-deck"
    home_alias.symlink_to(real_home, target_is_directory=True)

    class Account:
        pw_dir = str(home_alias)
        pw_uid = os.getuid()
        pw_gid = os.getgid()

    monkeypatch.setattr(pipewire.pwd, "getpwuid", lambda _uid: Account())
    fake = _FakeRunner()
    eq = PipeWireEq(runner=fake, name="X")
    eq._session = (os.getuid(), "/run/user/test", "deck")
    eq.is_supported = lambda: True
    fake._conf_path = eq._conf_path()

    assert eq._conf_path().startswith(str(real_home))
    assert eq.ensure_sink([0] * 10) is True
    assert Path(eq._conf_path()).exists()


def test_boot_activation_from_physical_default_preserves_user_volume(tmp_path):
    fake = _FakeRunner(downstream_vol="100%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10) is True
    assert fake.volume_sets("X EQ") == [
        ["pactl", "set-sink-volume", "X EQ", "100%"],
    ]
    assert ["pactl", "set-sink-volume", "alsa_speaker", "100%"] in fake.calls


def test_reassert_with_eq_already_default_never_stages_audible_volume(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "100%",
        "X EQ": "40%",
    })
    fake._default = "X EQ"
    fake._configured_default = "alsa_speaker"
    fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    eq._sleep = lambda _delay: None

    assert eq.ensure_sink([0] * 10) is True
    assert ["pactl", "set-sink-volume", "X EQ", "100%"] not in fake.calls
    assert fake._volumes["X EQ"] == "40%"


def test_same_curve_restarts_filter_chain_when_output_changes(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    initial_restarts = fake.calls.count(["systemctl", "--user", "restart", "filter-chain.service"])

    fake._default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert eq.ensure_sink([0] * 10) is True
    assert fake.calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    ) == initial_restarts + 1


def test_configured_output_change_survives_probe_then_apply(tmp_path):
    fake = _FakeRunner()
    fake._configured_default = "alsa_speaker"
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    assert eq._downstream_sink() == "alsa_speaker"

    fake._configured_default = "alsa_output.hdmi"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert eq._downstream_sink() == "alsa_output.hdmi"
    assert eq._downstream_sink() == "alsa_output.hdmi"
    assert eq.ensure_sink([0] * 10) is True
    assert eq._active_downstream == "alsa_output.hdmi"


def test_configured_output_change_makes_active_readback_fail_before_handoff(tmp_path):
    fake = _FakeRunner()
    fake._configured_default = "alsa_speaker"
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    assert eq.is_active() is True

    fake._configured_default = "alsa_output.hdmi"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert eq.is_active() is False
    assert eq._requested_downstream == "alsa_output.hdmi"


def test_route_change_restores_the_previous_output_volume(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._vol = "65%"
    fake._default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert eq.ensure_sink([0] * 10) is True

    assert fake.volume_sets("alsa_speaker")[-1] == [
        "pactl",
        "set-sink-volume",
        "alsa_speaker",
        "40%",
    ]


def test_teardown_restores_the_latest_selected_output(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    assert eq.ensure_sink([0] * 10) is True

    eq.teardown()

    assert fake._default == "bluez_output.headset"


def test_teardown_preserves_a_new_external_default_before_watcher_handoff(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    checkpoint = len(fake.calls)

    eq.teardown()

    assert fake._default == "bluez_output.headset"
    assert not any(call[:2] == ["pactl", "set-default-sink"] for call in fake.calls[checkpoint:])


def test_teardown_falls_back_to_a_live_sink_after_hot_unplug(tmp_path):
    fake = _FakeRunner()
    fake._default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10, balance=30) is True

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert eq.teardown() is False

    assert fake._default == "alsa_speaker"
    assert eq._route_state()["pending_restores"][0]["sink"] == (
        "bluez_output.headset"
    )

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
    )
    eq._monotonic = lambda: 100.0

    assert eq.teardown() is True
    assert eq.apply_diagnostics()["ok"] is True


def test_route_handoff_retargets_while_eq_remains_default(tmp_path):
    fake = _FakeRunner()
    fake._default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    checkpoint = len(fake.calls)

    assert eq.ensure_sink([0] * 10) is True

    handoff = fake.calls[checkpoint:]
    restart = handoff.index(["systemctl", "--user", "restart", "filter-chain.service"])
    eq_default = handoff.index(["pactl", "set-default-sink", "X EQ"])
    assert ["pactl", "set-default-sink", "alsa_speaker"] not in handoff
    assert restart < eq_default
    assert fake._link_target == "alsa_speaker"


def test_new_bluetooth_output_replaces_speaker_while_eq_is_default(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tSUSPENDED\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert eq.ensure_sink([0] * 10) is True
    assert eq._active_downstream == "bluez_output.headset"
    assert fake._link_target == "bluez_output.headset"
    assert eq._route_state()["sink"] == "bluez_output.headset"


def test_multiple_new_bluetooth_outputs_do_not_override_current_route(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset-a\tPipeWire\t...\tSUSPENDED\n"
        "3\tbluez_output.headset-b\tPipeWire\t...\tSUSPENDED\n"
        "4\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert eq.ensure_sink([0] * 10) is True
    assert eq._active_downstream == "alsa_speaker"
    assert fake._link_target == "alsa_speaker"
    assert eq._route_state()["sink"] == "alsa_speaker"


def test_empty_sink_inventory_does_not_make_existing_bluetooth_look_new(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tSUSPENDED\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    assert eq._active_downstream == "alsa_speaker"

    fake._sinks = ""
    assert eq._downstream_sink() is None

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tSUSPENDED\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )

    assert eq.ensure_sink([0] * 10) is True
    assert eq._active_downstream == "alsa_speaker"
    assert fake._link_target == "alsa_speaker"


def test_initial_empty_sink_inventory_is_unconfirmed(tmp_path):
    fake = _FakeRunner()
    fake._default = "X EQ"
    fake._sinks = ""
    eq = _make_eq(tmp_path, fake, conf_exists=False)

    assert eq._downstream_sink() is None
    assert eq._known_downstreams is None


def test_route_handoff_defers_restore_and_reselects_returning_bluetooth(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    fake._default = "bluez_output.headset"
    fake._configured_default = "bluez_output.headset"
    fake._link_target = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._configured_default = "alsa_speaker"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    run = eq._runner

    def disconnected_headset_has_no_readback(argv, timeout=8):
        if argv in (
            ["pactl", "get-sink-volume", "bluez_output.headset"],
            ["pactl", "get-sink-mute", "bluez_output.headset"],
        ):
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = disconnected_headset_has_no_readback

    assert eq.ensure_sink([0] * 10) is True
    assert eq.is_active() is True
    assert eq._route_state()["pending_restores"] == [{
        "sink": "bluez_output.headset",
        "volumes": ["65%"],
        "muted": False,
    }]

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq._runner = run

    assert eq.ensure_sink([0] * 10) is True
    state = eq._route_state()
    assert eq._active_downstream == "bluez_output.headset"
    assert state["sink"] == "bluez_output.headset"
    assert state["physical_volumes"] == ["65%"]
    assert state["pending_restores"] == []


def test_route_handoff_stages_eq_before_republishing_it(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._default = "bluez_output.headset"
    fake._configured_default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    checkpoint = len(fake.calls)

    assert eq.ensure_sink([0] * 10) is True

    handoff = fake.calls[checkpoint:]
    stage = handoff.index(["pactl", "set-sink-volume", "X EQ", "100%"])
    switch = handoff.index(["pactl", "set-default-sink", "X EQ"])
    commit = handoff.index(["pactl", "set-sink-volume", "X EQ", "40%"])
    pin = handoff.index([
        "pactl", "set-sink-volume", "bluez_output.headset", "100%"
    ])
    assert stage < switch < commit < pin
    assert eq._route_state()["sink"] == "bluez_output.headset"


def test_eq_default_route_handoff_restores_old_sink_after_restart(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake._configured_default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    checkpoint = len(fake.calls)

    assert eq.ensure_sink([0] * 10) is True

    handoff = fake.calls[checkpoint:]
    restart = handoff.index([
        "systemctl", "--user", "restart", "filter-chain.service"
    ])
    restore = handoff.index([
        "pactl", "set-sink-volume", "alsa_speaker", "40%"
    ])
    assert restart < restore


def test_route_handoff_fails_honestly_when_target_link_is_not_confirmed(tmp_path):
    fake = _FakeRunner()
    fake._default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    assert eq.ensure_sink([0] * 10) is True

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    checkpoint = len(fake.calls)
    fake._configured_target = None
    run = eq._runner

    def keep_stale_link(argv, timeout=8):
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            fake.calls.append(argv)
            fake._service_generation += 1
            return ""
        return run(argv, timeout)

    eq._runner = keep_stale_link

    assert eq.ensure_sink([0] * 10) is False

    handoff = fake.calls[checkpoint:]
    assert ["systemctl", "--user", "restart", "filter-chain.service"] in handoff
    assert fake._default == "alsa_speaker"
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "target_link_not_confirmed",
        "downstream": "alsa_speaker",
        "bypass_confirmed": True,
    }


def test_output_change_during_apply_aborts_before_restarting_old_target(tmp_path):
    fake = _FakeRunner()
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tIDLE\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)

    def change_output_while_writing(*_args, **_kwargs):
        fake._default = "alsa_output.hdmi"
        return True

    eq._write_conf = change_output_while_writing

    assert eq.ensure_sink([0] * 10) is False

    assert ["systemctl", "--user", "restart", "filter-chain.service"] not in fake.calls
    assert not os.path.exists(eq._conf_path())
    assert not os.path.exists(f"{eq._conf_path()}.first-enable-pending")
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "downstream_changed",
        "downstream": "alsa_speaker",
        "current": "alsa_output.hdmi",
    }


def test_ensure_sink_uses_only_the_canonical_pactl_default_write(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None

    assert eq.ensure_sink([0] * 10) is True
    assert ["pactl", "set-default-sink", "X EQ"] in fake.calls
    assert not any(
        call[:5] == [
            "pw-metadata", "-n", "default", "0", "default.audio.sink"
        ]
        for call in fake.calls
    )


def test_default_probe_uses_short_subprocess_timeouts(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._sleep = lambda _delay: None
    timeouts = []

    def bounded_runner(argv, timeout=8):
        if argv[0] in ("pactl", "pw-metadata"):
            timeouts.append(timeout)
        return fake(argv, timeout)

    eq._runner = bounded_runner

    assert eq._set_default_confirmed("X EQ", "alsa_speaker") is True
    assert timeouts
    assert max(timeouts) <= 1


def test_default_probe_has_a_finite_end_to_end_budget(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    now = {"value": 0.0}

    eq._monotonic = lambda: now["value"]
    run = eq._runner

    def reject_default(argv, timeout=8):
        now["value"] += 3.0
        if argv == ["pactl", "set-default-sink", "X EQ"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = reject_default

    assert eq._set_default_confirmed("X EQ", "alsa_speaker") is False
    assert eq._default_failure == {
        "reason": "default_confirmation_timeout",
        "current": "alsa_speaker",
    }
    assert fake.calls.count(["pactl", "set-default-sink", "X EQ"]) < 5


def test_ensure_sink_journals_physical_output_before_configured_default_is_eq(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)

    assert eq.ensure_sink([0] * 10) is True
    assert fake._configured_default == "X EQ"
    assert eq._route_state() == {
        "sink": "alsa_speaker",
        "volume": "40%",
        "phase": "active",
        "muted": False,
        "physical_volumes": ["40%"],
        "physical_muted": False,
        "pending_restores": [],
    }


def test_empty_readbacks_never_confirm_bypass_or_sink_absence(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    eq._sleep = lambda _delay: None
    eq._runner = lambda _argv, timeout=8: ""

    assert eq._bypass_eq_default("alsa_speaker") is False
    assert eq._sink_absent_confirmed("X EQ") is False


def test_ensure_sink_default_confirmation_retry_is_bounded(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    eq._sleep = lambda _delay: None
    run = eq._runner

    def never_confirm(argv, timeout=8):
        if argv == ["pactl", "set-default-sink", "X EQ"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = never_confirm

    assert eq.ensure_sink([0] * 10) is False
    assert fake.calls.count(["pactl", "set-default-sink", "X EQ"]) == 3


def test_failed_restart_does_not_publish_new_curve_or_restart_again_immediately(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    eq._monotonic = lambda: 100.0
    run = eq._runner

    def fail_restart(argv, timeout=8):
        if argv == ["systemctl", "--user", "is-active", "filter-chain.service"]:
            fake.calls.append(argv)
            return "failed"
        return run(argv, timeout)

    eq._runner = fail_restart

    assert eq.ensure_sink([3] * 10) is False
    restarts = fake.calls.count(["systemctl", "--user", "restart", "filter-chain.service"])
    assert eq.is_active() is False
    assert eq.apply_diagnostics()["reason"] == "service_restart_failed"

    assert eq.ensure_sink([3] * 10) is False
    assert fake.calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    ) == restarts
    assert eq.apply_diagnostics()["reason"] == "service_restart_backoff"


def test_noop_restart_does_not_publish_a_new_curve(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10) is True
    run = eq._runner

    def ignore_restart(argv, timeout=8):
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = ignore_restart

    assert eq.ensure_sink([3] * 10) is False
    assert eq.apply_diagnostics()["reason"] == "service_restart_failed"


def test_missing_restart_token_before_a_noop_fails_closed(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    reads = 0
    run = eq._runner

    def missing_before(argv, timeout=8):
        nonlocal reads
        if argv == [
            "systemctl",
            "--user",
            "show",
            "filter-chain.service",
            "--property=InvocationID",
            "--property=MainPID",
            "--value",
        ]:
            reads += 1
            if reads == 1:
                fake.calls.append(argv)
                return ""
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = missing_before

    assert eq._restart() is False


def test_restart_retry_budget_is_finite_for_an_unchanged_request(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    run = eq._runner

    def fail_restart(argv, timeout=8):
        if argv == ["systemctl", "--user", "is-active", "filter-chain.service"]:
            fake.calls.append(argv)
            return "failed"
        return run(argv, timeout)

    eq._runner = fail_restart

    for _ in range(10):
        assert eq.ensure_sink([3] * 10) is False
        now["value"] += 120

    assert fake.calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    ) == 3
    assert eq.apply_diagnostics()["reason"] == "service_restart_retry_exhausted"

    restarts = fake.calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    )

    def lose_service_readback(argv, timeout=8):
        if argv[:3] == ["systemctl", "--user", "show"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = lose_service_readback
    assert eq.ensure_sink([3] * 10) is False
    assert fake.calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    ) == restarts


def test_default_confirmation_failure_has_one_finite_retry_budget(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    run = eq._runner

    def reject_eq_default(argv, timeout=8):
        if argv[:5] == [
            "pw-metadata", "-n", "default", "0", "default.audio.sink"
        ] or argv == ["pactl", "set-default-sink", "X EQ"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = reject_eq_default

    for _ in range(10):
        assert eq.ensure_sink([0] * 10) is False
        now["value"] += 120

    assert fake.calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    ) == 1
    assert fake.calls.count(["pactl", "set-default-sink", "X EQ"]) == 9
    assert eq.apply_diagnostics()["reason"] == "default_sink_retry_exhausted"


@pytest.mark.parametrize("recovers,split", [(True, False), (False, False), (True, True)])
def test_go_s_wrong_eq_link_gets_one_bounded_rebind(tmp_path, recovers, split):
    fake = _FakeRunner("81%")
    speaker = "alsa_output.pci-0000_c3_00.6.HiFi__Speaker__sink"
    fake._default = "GO S EQ"
    fake._sinks = (
        "44\tGO S EQ\tPipeWire\t...\tRUNNING\n"
        f"65\t{speaker}\tPipeWire\t...\tRUNNING\n"
        "681\tLegion Go S EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    eq._label = "Legion Go S EQ"
    now = 100.0
    eq._monotonic = lambda: now
    restart = ["systemctl", "--user", "restart", "filter-chain.service"]

    def run(argv, timeout=8):
        result = fake(argv, timeout)
        if argv == restart and (not recovers or fake.calls.count(restart) == 1):
            fake._link_target = speaker
        if split and argv == ["pw-link", "-l"] and fake._link_target == speaker:
            result = result.replace(f"{speaker}:playback_FR", "GO S EQ:playback_FR")
        return result

    eq._runner = run
    gains = [0, 1, 2, 1, -1, -2, -2, -1, 0, 1]
    assert not eq.ensure_sink(gains)
    assert fake._default == "GO S EQ"
    fake._volume_channels["GO S EQ"] = ("31%", "31%")
    fake._mutes["GO S EQ"] = True
    for _ in range(6):
        now += 120
        active = eq.ensure_sink(gains)
        assert eq._sink_volume_pct(fake._default) == "31%"
        assert fake._mutes[fake._default]
    assert active is recovers
    assert fake.calls.count(restart) == 2
    assert fake._default == ("Legion Go S EQ" if recovers else "GO S EQ")
    if not recovers:
        assert eq.apply_diagnostics()["reason"] == "target_link_retry_exhausted"
        fake._volume_channels["GO S EQ"] = ("17%", "17%")
        fake._mutes["GO S EQ"] = False
        fake._link_target = "GO S EQ"
        assert eq.ensure_sink(gains)
        assert eq.eq_volume() == "17%"
        assert not fake._mutes[fake._default]
        assert fake.calls.count(restart) == 2


@pytest.mark.parametrize("restart", [False, True])
def test_teardown_during_link_backoff_keeps_downstream_controls(tmp_path, restart):
    fake = _FakeRunner("41%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    fake._volume_channels["alsa_speaker"] = ("18%", "18%")
    fake._mutes["alsa_speaker"] = True
    if restart:
        eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.teardown()
    assert eq._sink_volume_pcts("alsa_speaker") == ("18%", "18%")
    assert fake._mutes["alsa_speaker"]


def test_teardown_retry_does_not_restore_inactive_eq_over_bypass(tmp_path, monkeypatch):
    fake = _FakeRunner("41%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    monkeypatch.setattr(eq, "_remove_entry", lambda path: False)
    assert not eq.teardown()
    fake._volume_channels["alsa_speaker"] = ("18%", "18%")
    fake._mutes["alsa_speaker"] = True
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.teardown()
    assert eq._sink_volume_pcts("alsa_speaker") == ("18%", "18%")
    assert fake._mutes["alsa_speaker"]


@pytest.mark.parametrize("operation", ["teardown", "handoff"])
def test_switching_outputs_during_bypass_never_writes_to_the_released_speaker(tmp_path, operation):
    fake = _FakeRunner(downstream_vol={"alsa_speaker": "81%", "bluez_output.headset": "31%"})
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    fake._volume_channels["alsa_speaker"] = ("18%", "18%")
    fake._mutes["alsa_speaker"] = True
    fake._default = fake._configured_default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    if operation == "handoff":
        assert eq.ensure_sink([0] * 10)
    assert eq.teardown()
    assert eq._sink_volume_pcts("alsa_speaker") == ("18%", "18%")
    assert fake._mutes["alsa_speaker"]


def test_reconnected_active_filter_keeps_changes_during_bypass(tmp_path):
    fake = _FakeRunner("41%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    assert fake._default == "alsa_speaker"
    fake._volume_channels["alsa_speaker"] = ("18%", "18%")
    fake._mutes["alsa_speaker"] = True
    fake._link_target = "alsa_speaker"
    eq._monotonic = lambda: eq._retry_at + 1
    assert eq.ensure_sink([0] * 10)
    assert eq.eq_volume() == "18%"
    assert fake._mutes["X EQ"]


def test_surround_bypass_reconnects_and_releases_with_the_users_channel_levels(tmp_path):
    fake = _FakeRunner()
    sink = "alsa_speaker"
    fake._volume_channels[sink] = ("100%", "100%", "120%", "87%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    chosen = ("40%", "60%", "72%", "50%")
    fake._volume_channels[sink] = chosen
    fake._link_target = sink
    eq._monotonic = lambda: eq._retry_at + 1
    assert eq.ensure_sink([0] * 10)
    assert eq.eq_volume() == "72%"
    assert eq.teardown()
    assert eq._sink_volume_pcts(sink) == chosen


@pytest.mark.parametrize("low", [("0%",) * 4, ("2%",) * 4, ("2%", "2%", "2%", "1%")])
def test_surround_bypass_keeps_the_channel_curve_at_low_volume(tmp_path, low):
    fake = _FakeRunner()
    sink = "alsa_speaker"
    fake._volume_channels[sink] = ("100%", "100%", "120%", "87%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    fake._volume_channels[sink] = low
    fake._link_target = sink
    eq._monotonic = lambda: eq._retry_at + 1
    assert eq.ensure_sink([0] * 10)
    assert eq.eq_volume() == low[0]
    fake._volume_channels["X EQ"] = ("50%", "50%")
    assert eq.teardown()
    assert eq._sink_volume_pcts(sink) == ("50%", "50%", "60%", "44%")


@pytest.mark.parametrize("operation", ["reconnect", "teardown"])
@pytest.mark.parametrize("failure", ["default", "service"])
def test_failed_reconnect_during_bypass_keeps_the_users_volume(tmp_path, operation, failure):
    fake = _FakeRunner("41%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    now = [100.0]
    eq._monotonic = lambda: now[0]
    assert eq.ensure_sink([0] * 10)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    fake._link_target = "alsa_speaker"
    now[0] += 200
    run, restart = eq._runner, eq._restart
    gains = [0] * 10
    if failure == "default":
        eq._runner = lambda argv, timeout=8: (
            "" if argv == ["pactl", "set-default-sink", "X EQ"] else run(argv, timeout)
        )
    else:
        gains = [1] * 10
        eq._restart = lambda: False
    assert not eq.ensure_sink(gains)
    eq._runner, eq._restart = run, restart
    fake._volume_channels["alsa_speaker"] = ("18%", "18%")
    fake._mutes["alsa_speaker"] = True
    now[0] += 200
    if operation == "reconnect":
        assert eq.ensure_sink(gains)
        assert eq.eq_volume() == "18%"
        assert fake._mutes["X EQ"]
    assert eq.teardown()
    assert set(eq._sink_volume_pcts("alsa_speaker")) == {"18%"}
    assert fake._mutes["alsa_speaker"]


def _active_eq(tmp_path, level="41%"):
    fake = _FakeRunner(level)
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    now = [100.0]
    eq._monotonic = lambda: now[0]
    assert eq.ensure_sink([0] * 10)

    def wait():
        now[0] += 200
    return fake, eq, wait


def _user_level(fake, eq, left="18%", right=None, muted=False):
    fake._volume_channels["alsa_speaker"] = (left, right or left)
    fake._mutes["alsa_speaker"] = muted


def _lost_readback(eq):
    """The default switch lands, but pactl stops answering before it is confirmed."""
    run, lost = eq._runner, []

    def runner(argv, timeout=8):
        if argv[:2] == ["pactl", "set-default-sink"]:
            lost.append(True)
        return "" if lost and argv == ["pactl", "get-default-sink"] else run(argv, timeout)
    eq._runner = runner
    return run


@pytest.mark.parametrize("bypassed", [False, True])
def test_interrupted_output_switch_never_adopts_the_provisional_level(tmp_path, bypassed):
    fake, eq, wait = _active_eq(tmp_path)
    if bypassed:
        fake._link_target = ""
        assert not eq.ensure_sink([0] * 10)
        _user_level(fake, eq)
        fake._link_target = "alsa_speaker"
        wait()
    fake._default = "alsa_speaker"
    run = _lost_readback(eq)
    assert not eq.ensure_sink([0] * 10)
    eq._runner = run
    wait()
    assert eq.ensure_sink([0] * 10)
    assert eq.eq_volume() == ("18%" if bypassed else "41%")


@pytest.mark.parametrize("failure", ["service", "default"])
@pytest.mark.parametrize("operation", ["retry", "teardown", "reload"])
def test_failed_reapply_hands_the_output_back_to_the_user(tmp_path, failure, operation):
    fake, eq, wait = _active_eq(tmp_path)
    run, restart, gains = eq._runner, eq._restart, [1] * 10
    if failure == "service":
        eq._restart = lambda: False
    else:
        gains = [0] * 10
        fake._default = "alsa_speaker"
        eq._runner = lambda argv, timeout=8: (
            "" if argv == ["pactl", "set-default-sink", eq._label] else run(argv, timeout)
        )
    assert not eq.ensure_sink(gains)
    assert eq._sink_volume_pcts("alsa_speaker")[0] == "41%"
    _user_level(fake, eq, muted=True)
    eq._runner, eq._restart = run, restart
    wait()
    if operation == "reload":
        eq = _make_eq(tmp_path, fake, conf_exists=True)
    if operation == "teardown":
        assert eq.teardown()
        assert eq._sink_volume_pcts("alsa_speaker")[0] == "18%"
        assert fake._mutes["alsa_speaker"] is True
    else:
        assert eq.ensure_sink(gains)
        assert eq.eq_volume() == "18%"
        assert fake._mutes[eq._label] is True


def test_failed_reconnect_keeps_the_users_stereo_balance(tmp_path):
    fake, eq, wait = _active_eq(tmp_path)
    run = eq._runner
    eq._runner = lambda argv, timeout=8: "" if argv == ["pw-link", "-l"] else run(argv, timeout)
    assert not eq.ensure_sink([0] * 10)
    _user_level(fake, eq, "30%", "60%")
    wait()
    assert not eq.ensure_sink([1] * 10)
    assert eq._sink_volume_pcts("alsa_speaker") == ("30%", "60%")


def test_volume_changed_while_the_filter_restarts_is_kept(tmp_path):
    fake, eq, wait = _active_eq(tmp_path)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    wait()
    restart = eq._restart

    def restarting():
        _user_level(fake, eq, "10%")
        return restart()
    eq._restart = restarting
    assert eq.ensure_sink([1] * 10)
    assert eq.eq_volume() == "10%"


@pytest.mark.parametrize("operation", ["retry", "teardown"])
def test_eq_picked_by_hand_during_bypass_starts_from_the_speaker_level(tmp_path, operation):
    fake, eq, wait = _active_eq(tmp_path)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    _user_level(fake, eq, muted=True)
    fake._default, fake._link_target = eq._label, "alsa_speaker"
    wait()
    if operation == "retry":
        assert eq.ensure_sink([0] * 10)
        assert eq.eq_volume() == "18%"
        assert fake._mutes[eq._label] is True
    else:
        assert eq.teardown()
        assert eq._sink_volume_pcts("alsa_speaker")[0] == "18%"
        assert fake._mutes["alsa_speaker"] is True


def test_unsaved_bypass_still_leaves_the_user_in_control(tmp_path):
    fake, eq, wait = _active_eq(tmp_path)
    fake._link_target = ""
    persist = eq._persist_route_state
    eq._persist_route_state = lambda *args, **kwargs: args[2] != "bypassed" and persist(*args, **kwargs)
    assert not eq.ensure_sink([0] * 10)
    eq._persist_route_state = persist
    _user_level(fake, eq)
    wait()
    assert not eq.ensure_sink([0] * 10)
    assert eq._sink_volume_pcts("alsa_speaker")[0] == "18%"


def test_bypass_teardown_keeps_restores_for_a_disconnected_output(tmp_path):
    fake = _FakeRunner("41%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10)
    fake._link_target = ""
    assert not eq.ensure_sink([0] * 10)
    pending = [{"sink": "bluez_output.headset", "volumes": ["30%"], "muted": False}]
    eq._pending_restores = pending
    state = eq._route_state()
    assert eq._persist_route_state(
        state["sink"], state["volume"], "bypassed", state["muted"],
        state["physical_volumes"], state["physical_muted"],
    )
    (tmp_path / "pdc-eq.conf").unlink()
    fake._sinks = "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert not eq.teardown()
    assert eq._route_state()["pending_restores"] == pending


def test_link_readback_failure_does_not_restart_same_config_repeatedly(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    eq._sleep = lambda _delay: None
    run = eq._runner

    def hide_links(argv, timeout=8):
        if argv == ["pw-link", "-l"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = hide_links

    assert eq.ensure_sink([0] * 10) is False
    restarts = fake.calls.count(["systemctl", "--user", "restart", "filter-chain.service"])
    assert eq.ensure_sink([0] * 10) is False
    assert fake.calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    ) == restarts


def test_support_requires_pw_link_for_route_readback(monkeypatch):
    monkeypatch.setattr(pipewire, "filter_chain_module", lambda: "/lib/filter-chain.so")
    monkeypatch.setattr(pipewire, "resolve_bin", lambda name: name)
    monkeypatch.setattr(pipewire.shutil, "which", lambda _name: None)
    eq = PipeWireEq(runner=_FakeRunner(), name="X")
    eq._session = (1000, "/run/user/1000", "deck")

    assert eq.is_supported() is False


def test_support_requires_pactl_for_confirmed_handoffs(monkeypatch):
    monkeypatch.setattr(pipewire, "filter_chain_module", lambda: "/lib/filter-chain.so")
    eq = PipeWireEq(runner=_FakeRunner(), name="X")
    eq._session = (1000, "/run/user/1000", "deck")
    eq._binary_available = lambda name: name != "pactl"

    assert eq.is_supported() is False


def test_support_accepts_tools_resolved_outside_the_process_path(monkeypatch):
    monkeypatch.setattr(pipewire, "filter_chain_module", lambda: "/lib/filter-chain.so")
    monkeypatch.setattr(pipewire, "resolve_bin", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(pipewire.shutil, "which", lambda _name: None)
    eq = PipeWireEq(runner=_FakeRunner(), name="X")
    eq._session = (1000, "/run/user/1000", "deck")

    assert eq.is_supported() is True


def test_ensure_sink_refuses_to_enable_without_physical_downstream(tmp_path):
    fake = _FakeRunner()
    fake._default = "X EQ"
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._downstream_sink = lambda: None

    assert eq.ensure_sink([0] * 10) is False

    assert ["systemctl", "--user", "restart", "filter-chain.service"] not in fake.calls
    assert not any(call[:2] == ["pactl", "set-default-sink"] for call in fake.calls)
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "downstream_missing",
    }


def test_ensure_sink_requires_default_sink_readback(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)

    def ignore_default_change(argv, timeout=8):
        if argv[:5] == [
            "pw-metadata", "-n", "default", "0", "default.audio.sink"
        ] or argv == ["pactl", "set-default-sink", "X EQ"]:
            fake.calls.append(argv)
            return ""
        return fake(argv, timeout)

    eq._runner = ignore_default_change

    assert eq.ensure_sink([0] * 10) is False

    assert fake.volume_sets("alsa_speaker") == [
        ["pactl", "set-sink-volume", "alsa_speaker", "40%"],
    ]
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "default_sink_not_confirmed",
        "downstream": "alsa_speaker",
        "bypass_confirmed": True,
        "current": "alsa_speaker",
    }


def test_failed_first_enable_rolls_back_and_retry_preserves_volume(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    conf = eq._conf_path()
    eq._write_conf = lambda *a, **k: Path(conf).write_text("x") > 0
    block_default = {"enabled": True}
    run = eq._runner

    def fail_first_default_change(argv, timeout=8):
        targets_eq = (
            argv[:5]
            == ["pw-metadata", "-n", "default", "0", "default.audio.sink"]
            or argv == ["pactl", "set-default-sink", "X EQ"]
        )
        if targets_eq and block_default["enabled"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = fail_first_default_change

    assert eq.ensure_sink([0] * 10) is False
    assert Path(conf).exists()
    assert eq._route_state()["phase"] == "prepared"
    block_default["enabled"] = False
    now["value"] += 16
    assert eq.ensure_sink([0] * 10) is True

    assert fake.volume_sets("X EQ") == [
        ["pactl", "set-sink-volume", "X EQ", "100%"],
        ["pactl", "set-sink-volume", "X EQ", "100%"],
        ["pactl", "set-sink-volume", "X EQ", "40%"],
    ]
    assert fake.volume_sets("alsa_speaker") == [
        ["pactl", "set-sink-volume", "alsa_speaker", "40%"],
        ["pactl", "set-sink-volume", "alsa_speaker", "100%"],
    ]


def test_first_enable_restart_retry_still_carries_the_physical_volume(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    run = eq._runner

    def fail_restart(argv, timeout=8):
        if argv == ["systemctl", "--user", "is-active", "filter-chain.service"]:
            fake.calls.append(argv)
            return "failed"
        return run(argv, timeout)

    eq._runner = fail_restart
    assert eq.ensure_sink([0] * 10) is False

    eq._runner = run
    now["value"] += 16
    assert eq.ensure_sink([0] * 10) is True
    assert fake.volume_sets("X EQ") == [
        ["pactl", "set-sink-volume", "X EQ", "100%"],
        ["pactl", "set-sink-volume", "X EQ", "40%"],
    ]


def test_first_enable_volume_handoff_survives_a_process_restart(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    run = eq._runner

    def fail_restart(argv, timeout=8):
        if argv == ["systemctl", "--user", "is-active", "filter-chain.service"]:
            fake.calls.append(argv)
            return "failed"
        return run(argv, timeout)

    eq._runner = fail_restart
    assert eq.ensure_sink([0] * 10) is False

    recovered_fake = _FakeRunner(downstream_vol="100%")
    recovered = _make_eq(tmp_path, recovered_fake, conf_exists=True)
    assert recovered.ensure_sink([0] * 10) is True
    assert recovered_fake.volume_sets("X EQ") == [
        ["pactl", "set-sink-volume", "X EQ", "100%"],
        ["pactl", "set-sink-volume", "X EQ", "40%"],
    ]


def test_disable_after_failed_first_enable_does_not_change_physical_volume(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    conf = eq._conf_path()
    eq._write_conf = lambda *a, **k: Path(conf).write_text("x") > 0

    def ignore_default_change(argv, timeout=8):
        if argv[:5] == [
            "pw-metadata", "-n", "default", "0", "default.audio.sink"
        ] or argv == ["pactl", "set-default-sink", "X EQ"]:
            fake.calls.append(argv)
            return ""
        return fake(argv, timeout)

    eq._runner = ignore_default_change
    assert eq.ensure_sink([0] * 10) is False

    eq.teardown()

    assert fake.volume_sets("alsa_speaker")[-1] == [
        "pactl", "set-sink-volume", "alsa_speaker", "40%"
    ]
    assert eq.is_active() is False


def test_active_state_drops_when_downstream_disappears(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    assert eq.is_active() is True
    eq._downstream_sink = lambda: None

    assert eq.ensure_sink([0] * 10) is False

    assert eq.is_active() is False
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "downstream_missing",
    }


def test_active_state_drops_when_eq_output_is_linked_to_another_sink(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._link_target = "bluez_output.wrong"

    assert eq.is_active() is False


def test_failed_changed_curve_invalidates_previous_active_state(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    eq._write_conf = lambda *args, **kwargs: False

    assert eq.ensure_sink([3] * 10) is False

    assert eq.is_active() is False
    assert fake._default == "alsa_speaker"
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "config_write_failed",
        "downstream": "alsa_speaker",
        "bypass_confirmed": True,
    }


def test_config_write_exception_bypasses_the_previous_eq(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    def fail_write(*_args, **_kwargs):
        raise OSError("disk unavailable")

    eq._write_conf = fail_write

    assert eq.ensure_sink([3] * 10) is False

    assert fake._default == "alsa_speaker"
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "config_write_failed",
        "downstream": "alsa_speaker",
        "bypass_confirmed": True,
        "error": "OSError",
    }


def test_interrupted_first_config_write_is_safe_across_process_restart(
    tmp_path, monkeypatch
):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._write_conf = PipeWireEq._write_conf.__get__(eq, PipeWireEq)
    replace = os.replace
    attempts = 0

    def interrupt_first_replace(source, destination, *args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("interrupted write")
        return replace(source, destination, *args, **kwargs)

    monkeypatch.setattr(os, "replace", interrupt_first_replace)

    assert eq.ensure_sink([0] * 10) is False
    assert not os.path.exists(eq._conf_path())
    assert not os.path.exists(f"{eq._conf_path()}.pending")
    assert fake._default == "alsa_speaker"

    recovered = _make_eq(tmp_path, fake, conf_exists=False)
    recovered._write_conf = PipeWireEq._write_conf.__get__(recovered, PipeWireEq)
    assert recovered.ensure_sink([0] * 10) is True
    assert fake.volume_sets("X EQ")[-1] == [
        "pactl",
        "set-sink-volume",
        "X EQ",
        "40%",
    ]


def test_first_enable_volume_survives_a_crash_after_config_publish(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    real_write = PipeWireEq._write_conf.__get__(eq, PipeWireEq)

    def crash_after_publish(*args, **kwargs):
        assert real_write(*args, **kwargs) is True
        raise RuntimeError("process terminated")

    eq._write_conf = crash_after_publish

    crashed = False
    try:
        eq.ensure_sink([0] * 10)
    except RuntimeError:
        crashed = True
    assert crashed is True
    assert os.path.exists(eq._conf_path())
    assert os.path.exists(f"{eq._conf_path()}.first-enable-pending")

    recovered = _make_eq(tmp_path, fake, conf_exists=True)
    assert recovered.ensure_sink([0] * 10) is True
    assert fake.volume_sets("X EQ")[-1] == [
        "pactl",
        "set-sink-volume",
        "X EQ",
        "40%",
    ]
    assert recovered._route_state()["phase"] == "active"


def test_first_enable_rejects_a_crash_marker_from_another_output(tmp_path):
    fake = _FakeRunner(
        downstream_vol={"alsa_speaker": "40%", "alsa_output.hdmi": "20%"}
    )
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tIDLE\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    real_write = PipeWireEq._write_conf.__get__(eq, PipeWireEq)

    def change_output_and_crash(*args, **kwargs):
        assert real_write(*args, **kwargs) is True
        fake._default = "alsa_output.hdmi"
        raise RuntimeError("process terminated")

    eq._write_conf = change_output_and_crash

    try:
        eq.ensure_sink([0] * 10)
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected simulated process termination")

    recovered = _make_eq(tmp_path, fake, conf_exists=True)
    assert recovered.ensure_sink([0] * 10) is True
    assert fake.volume_sets("X EQ")[-1] == [
        "pactl",
        "set-sink-volume",
        "X EQ",
        "20%",
    ]


def test_failed_config_removal_keeps_the_route_scoped_volume_marker(
    tmp_path, monkeypatch
):
    fake = _FakeRunner(
        downstream_vol={"alsa_speaker": "40%", "alsa_output.hdmi": "20%"}
    )
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tIDLE\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    conf_path = eq._conf_path()
    writes = 0

    def write_and_change_output(*args, **kwargs):
        nonlocal writes
        writes += 1
        Path(conf_path).write_text("x")
        fake._configured_target = kwargs.get("downstream") or args[-1]
        if writes == 1:
            fake._default = "alsa_output.hdmi"
        return True

    eq._write_conf = write_and_change_output
    remove_entry = eq._remove_entry

    def reject_config_removal(path):
        if path == conf_path:
            return False
        return remove_entry(path)

    monkeypatch.setattr(eq, "_remove_entry", reject_config_removal)

    assert eq.ensure_sink([0] * 10) is False
    assert os.path.exists(conf_path)
    assert os.path.exists(f"{conf_path}.first-enable-pending")

    assert eq.ensure_sink([0] * 10) is True
    assert fake.volume_sets("X EQ")[-1] == [
        "pactl",
        "set-sink-volume",
        "X EQ",
        "20%",
    ]


def test_route_state_cleanup_failure_is_retained_until_teardown_can_retry(
    tmp_path, monkeypatch
):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    marker_path = f"{eq._conf_path()}.first-enable-pending"
    remove_entry = eq._remove_entry

    def reject_marker_removal(path):
        if path == marker_path:
            return False
        return remove_entry(path)

    monkeypatch.setattr(eq, "_remove_entry", reject_marker_removal)

    assert eq.ensure_sink([0] * 10) is True
    assert fake._default == "X EQ"
    assert os.path.exists(marker_path)
    assert eq.teardown() is False
    assert fake._default == "alsa_speaker"
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "teardown_marker_cleanup_failed",
        "downstream": "alsa_speaker",
    }

    monkeypatch.setattr(eq, "_remove_entry", remove_entry)
    now["value"] += 120
    assert eq.teardown() is True
    assert not os.path.exists(marker_path)


def test_config_write_failure_has_one_finite_retry_budget(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    writes = []
    eq._write_conf = lambda *_args, **_kwargs: writes.append(True) and False

    for _ in range(10):
        assert eq.ensure_sink([3] * 10) is False
        now["value"] += 120

    assert len(writes) == 3
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "config_write_retry_exhausted",
        "downstream": "alsa_speaker",
    }


def test_disable_after_failed_reapply_restores_owned_eq_volume(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    eq._write_conf = lambda *args, **kwargs: False
    assert eq.ensure_sink([3] * 10) is False

    eq.teardown()

    assert fake.volume_sets("alsa_speaker")[-1] == [
        "pactl",
        "set-sink-volume",
        "alsa_speaker",
        "40%",
    ]
    assert fake._default == "alsa_speaker"


def test_teardown_without_runtime_reports_pending_marker_cleanup_failure(
    tmp_path, monkeypatch
):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    marker_path = eq._pending_path()
    Path(marker_path).write_text('{"sink":"alsa_speaker","volume":"40%"}')
    remove_entry = eq._remove_entry

    def reject_marker_removal(path):
        if path == marker_path:
            return False
        return remove_entry(path)

    monkeypatch.setattr(eq, "_remove_entry", reject_marker_removal)

    assert eq.teardown() is False
    assert Path(marker_path).exists()
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "teardown_marker_cleanup_failed",
        "downstream": "alsa_speaker",
    }
    assert ["systemctl", "--user", "restart", "filter-chain.service"] not in fake.calls


def test_teardown_reports_marker_failure_after_restoring_audio(tmp_path, monkeypatch):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    marker_path = eq._pending_path()
    Path(marker_path).write_text('{"sink":"alsa_speaker","volume":"40%"}')
    remove_entry = eq._remove_entry

    def reject_marker_removal(path):
        if path == marker_path:
            return False
        return remove_entry(path)

    monkeypatch.setattr(eq, "_remove_entry", reject_marker_removal)

    assert eq.teardown() is False
    assert fake._default == "alsa_speaker"
    assert "\tX EQ\t" not in fake._sinks
    assert Path(marker_path).exists()
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "teardown_marker_cleanup_failed",
        "downstream": "alsa_speaker",
    }


def test_teardown_failure_bypasses_eq_and_retains_state_for_cleanup_retry(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    run = eq._runner

    def ignore_restart(argv, timeout=8):
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = ignore_restart

    assert eq.teardown() is False
    assert fake._default == "alsa_speaker"
    assert eq._orig_default == "alsa_speaker"
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "teardown_restart_failed",
        "downstream": "alsa_speaker",
        "bypass_confirmed": True,
    }


def test_teardown_cleans_a_persisted_eq_from_a_fresh_process(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    fake._default = "X EQ"
    fake._configured_default = "alsa_speaker"
    fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    eq = _make_eq(tmp_path, fake, conf_exists=True)

    assert eq.teardown() is True
    assert fake._default == "alsa_speaker"
    assert "\tX EQ\t" not in fake._sinks


def test_fresh_process_recovers_target_from_its_config_without_a_live_link(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "alsa_output.hdmi": "65%",
        "X EQ": "65%",
    })
    fake._default = "X EQ"
    fake._configured_default = "X EQ"
    fake._link_target = ""
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    Path(eq._conf_path()).write_text('target.object = "alsa_output.hdmi"')

    assert eq._downstream_sink() == "alsa_output.hdmi"
    assert eq.teardown() is True
    assert fake._default == "alsa_output.hdmi"


def test_fresh_process_rejects_ambiguous_targets_instead_of_guessing(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "alsa_output.hdmi": "65%",
        "X EQ": "40%",
    })
    fake._default = "X EQ"
    fake._configured_default = "X EQ"
    fake._link_target = ""
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\talsa_output.hdmi\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    Path(eq._conf_path()).write_text("invalid")

    assert eq._downstream_sink() is None
    assert eq.teardown() is False
    assert fake._default == "X EQ"


def test_teardown_hands_off_volume_and_default_before_removing_eq(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    checkpoint = len(fake.calls)

    assert eq.teardown() is True

    teardown = fake.calls[checkpoint:]
    volume = teardown.index([
        "pactl", "set-sink-volume", "alsa_speaker", "40%"
    ])
    default = teardown.index(["pactl", "set-default-sink", "alsa_speaker"])
    restart = teardown.index([
        "systemctl", "--user", "restart", "filter-chain.service"
    ])
    assert volume < default < restart


def test_fresh_teardown_prefers_pending_volume_over_staged_eq_volume(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "X EQ": "100%",
    })
    fake._default = "X EQ"
    fake._configured_default = "alsa_speaker"
    fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    Path(eq._pending_path()).write_text(
        '{"sink":"alsa_speaker","volume":"40%","phase":"prepared",'
        '"muted":false,"physical_volumes":["40%"],"physical_muted":false}'
    )

    assert eq.teardown() is True
    assert fake._default == "alsa_speaker"
    assert fake.volume_sets("alsa_speaker")[-1] == [
        "pactl",
        "set-sink-volume",
        "alsa_speaker",
        "40%",
    ]
    assert not Path(eq._pending_path()).exists()


def test_teardown_removes_an_orphan_eq_sink_without_a_config_file(tmp_path):
    fake = _FakeRunner()
    fake._sinks += "3\tX EQ\tPipeWire\t...\tIDLE\n"
    eq = _make_eq(tmp_path, fake, conf_exists=False)

    assert eq.teardown() is True
    assert fake.calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    ) == 1
    assert "\tX EQ\t" not in fake._sinks


def test_orphan_cleanup_retries_after_the_config_was_removed(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    fake._default = "X EQ"
    fake._configured_default = "alsa_speaker"
    fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    run = eq._runner

    def ignore_restart(argv, timeout=8):
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = ignore_restart
    assert eq.teardown() is False
    assert fake._default == "alsa_speaker"

    eq._runner = run
    now["value"] += 16
    assert eq.teardown() is True
    assert "\tX EQ\t" not in fake._sinks


def test_teardown_retry_budget_is_finite(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    run = eq._runner
    checkpoint = len(fake.calls)

    def fail_restart(argv, timeout=8):
        if argv == ["systemctl", "--user", "is-active", "filter-chain.service"]:
            fake.calls.append(argv)
            return "failed"
        return run(argv, timeout)

    eq._runner = fail_restart

    for _ in range(10):
        assert eq.teardown() is False
        now["value"] += 120

    calls = fake.calls[checkpoint:]
    assert calls.count(
        ["systemctl", "--user", "restart", "filter-chain.service"]
    ) == 3
    assert eq.apply_diagnostics()["reason"] == "teardown_retry_exhausted"


def test_teardown_rejects_a_restarted_service_that_still_exposes_eq_sink(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    fake._keep_eq_on_restart = True
    eq._sleep = lambda _delay: None

    assert eq.teardown() is False
    assert eq.apply_diagnostics()["reason"] == "teardown_sink_still_present"


def test_teardown_does_not_publish_success_without_default_handoff(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    run = eq._runner

    def reject_physical_default(argv, timeout=8):
        if argv == ["pactl", "set-default-sink", "alsa_speaker"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = reject_physical_default

    assert eq.teardown() is False
    assert eq._orig_default == "alsa_speaker"
    assert eq.apply_diagnostics() == {
        "ok": False,
        "reason": "teardown_default_not_confirmed",
        "downstream": "alsa_speaker",
    }


def test_route_state_rejects_schema_without_physical_ownership(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    Path(eq._pending_path()).write_text(
        '{"sink":"alsa_speaker","volume":"40%",'
        '"phase":"active","muted":true}'
    )

    assert eq._route_state() is None
    assert fake.volume_sets("alsa_speaker") == []


def test_route_state_migrates_the_original_two_field_journal(tmp_path):
    fake = _FakeRunner()
    fake._default = "X EQ"
    fake._mutes["X EQ"] = True
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    Path(eq._pending_path()).write_text(
        '{"sink":"alsa_speaker","volume":"40%"}'
    )

    assert eq._route_state() == {
        "sink": "alsa_speaker",
        "volume": "40%",
        "phase": "prepared",
        "muted": True,
        "physical_volumes": ["40%"],
        "physical_muted": False,
        "pending_restores": [],
    }


def test_two_field_journal_uses_live_physical_channels_and_default_mute(tmp_path):
    fake = _FakeRunner()
    fake._volume_channels["alsa_speaker"] = ("35%", "45%")
    fake._mutes["alsa_speaker"] = True
    fake._mutes["X EQ"] = False
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    Path(eq._pending_path()).write_text(
        '{"sink":"alsa_speaker","volume":"35%"}'
    )

    state = eq._route_state()
    assert state["muted"] is True
    assert state["physical_volumes"] == ["35%", "45%"]
    assert state["physical_muted"] is True


def test_route_state_rejects_incomplete_ownership_data(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    Path(eq._pending_path()).write_text(
        '{"sink":"alsa_speaker","volume":"40%","phase":"active"}'
    )

    assert eq._route_state() is None


def test_pin_aborts_before_mutation_without_a_complete_snapshot(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    run = eq._runner

    def omit_mute(argv, timeout=8):
        if argv == ["pactl", "get-sink-mute", "alsa_speaker"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = omit_mute

    assert eq._pin_downstream("alsa_speaker", 0) is False
    assert fake.volume_sets("alsa_speaker") == []


def test_restore_retains_ownership_until_readback_confirms_it(tmp_path):
    fake = _FakeRunner(downstream_vol="100%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    eq._downstream_volumes["alsa_speaker"] = ("40%",)
    eq._downstream_mutes["alsa_speaker"] = True
    run = eq._runner

    def ignore_restore(argv, timeout=8):
        if argv == ["pactl", "set-sink-volume", "alsa_speaker", "40%"]:
            fake.calls.append(argv)
            return ""
        return run(argv, timeout)

    eq._runner = ignore_restore

    assert eq._restore_downstream("alsa_speaker") is False
    assert eq._downstream_volumes["alsa_speaker"] == ("40%",)
    assert eq._downstream_mutes["alsa_speaker"] is True


def test_active_reapply_refreshes_live_volume_and_mute_in_the_journal(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._volumes["X EQ"] = "25%"
    fake._volume_channels["X EQ"] = ("25%",)
    fake._mutes["X EQ"] = True

    assert eq.ensure_sink([0] * 10) is True
    assert eq._route_state()["volume"] == "25%"
    assert eq._route_state()["muted"] is True
    assert eq._route_state()["physical_volumes"] == ["40%"]


def test_active_state_sync_refreshes_live_volume_and_mute(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._volumes["X EQ"] = "25%"
    fake._volume_channels["X EQ"] = ("25%",)
    fake._mutes["X EQ"] = True

    assert eq.sync_state() is True
    assert eq._route_state()["volume"] == "25%"
    assert eq._route_state()["muted"] is True
    assert eq._route_state()["physical_volumes"] == ["40%"]


def test_active_state_sync_restores_a_replugged_old_sink(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "100%",
        "bluez_output.headset": "100%",
        "X EQ": "25%",
    })
    fake._default = "X EQ"
    fake._link_target = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    Path(eq._pending_path()).write_text(json.dumps({
        "sink": "bluez_output.headset",
        "volume": "25%",
        "phase": "active",
        "muted": False,
        "physical_volumes": ["65%"],
        "physical_muted": False,
        "pending_restores": [{
            "sink": "alsa_speaker",
            "volumes": ["40%"],
            "muted": True,
        }],
    }))

    assert eq.sync_state() is True
    assert fake._volumes["alsa_speaker"] == "40%"
    assert fake._mutes["alsa_speaker"] is True
    assert fake._volumes["bluez_output.headset"] == "100%"
    assert eq._route_state()["pending_restores"] == []


def test_curve_restart_restores_journaled_eq_volume_and_mute(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake._volumes["X EQ"] = "25%"
    fake._volume_channels["X EQ"] = ("25%",)
    fake._mutes["X EQ"] = True
    run = eq._runner

    def reset_eq_controls_on_restart(argv, timeout=8):
        result = run(argv, timeout)
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            fake._volumes["X EQ"] = "100%"
            fake._volume_channels["X EQ"] = ("100%",)
            fake._mutes["X EQ"] = False
        return result

    eq._runner = reset_eq_controls_on_restart

    assert eq.ensure_sink([1] * 10) is True
    assert fake._volumes["X EQ"] == "25%"
    assert fake._mutes["X EQ"] is True
    assert eq._route_state()["volume"] == "25%"
    assert eq._route_state()["muted"] is True


def test_route_restart_preserves_live_state_newer_than_journal(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake._volumes["X EQ"] = "25%"
    fake._volume_channels["X EQ"] = ("25%",)
    fake._mutes["X EQ"] = True
    fake._configured_default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    run = eq._runner

    def reset_eq_controls_on_restart(argv, timeout=8):
        result = run(argv, timeout)
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            fake._volumes["X EQ"] = "100%"
            fake._volume_channels["X EQ"] = ("100%",)
            fake._mutes["X EQ"] = False
        return result

    eq._runner = reset_eq_controls_on_restart

    assert eq.ensure_sink([0] * 10) is True
    assert fake._volumes["X EQ"] == "25%"
    assert fake._mutes["X EQ"] is True
    assert eq._route_state()["sink"] == "bluez_output.headset"
    assert eq._route_state()["volume"] == "25%"
    assert eq._route_state()["muted"] is True


def test_curve_restart_crash_recovers_prepared_eq_volume_and_mute(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake._volumes["X EQ"] = "25%"
    fake._volume_channels["X EQ"] = ("25%",)
    fake._mutes["X EQ"] = True
    assert eq.sync_state() is True
    restart = eq._restart

    def crash_after_restart():
        assert restart() is True
        fake._volumes["X EQ"] = "100%"
        fake._volume_channels["X EQ"] = ("100%",)
        fake._mutes["X EQ"] = False
        raise RuntimeError("process terminated")

    eq._restart = crash_after_restart

    try:
        eq.ensure_sink([1] * 10)
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected simulated process termination")

    assert eq._route_state()["phase"] == "prepared"
    assert eq._route_state()["volume"] == "25%"
    assert eq._route_state()["muted"] is True

    recovered = _make_eq(tmp_path, fake, conf_exists=True)

    assert recovered.ensure_sink([1] * 10) is True
    assert fake._volumes["X EQ"] == "25%"
    assert fake._mutes["X EQ"] is True


def test_activation_rejects_a_missing_final_mute_readback(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    run = eq._runner
    reads = {"eq_mute": 0}

    def lose_final_mute(argv, timeout=8):
        if argv == ["pactl", "get-sink-mute", "X EQ"]:
            reads["eq_mute"] += 1
            if reads["eq_mute"] == 2:
                fake.calls.append(argv)
                return ""
        return run(argv, timeout)

    eq._runner = lose_final_mute

    assert eq.ensure_sink([0] * 10) is False
    assert eq.apply_diagnostics()["reason"] == "route_state_write_failed"


def test_fresh_backend_preserves_live_eq_state_and_physical_snapshot(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    fake._volumes["X EQ"] = "25%"
    fake._volume_channels["X EQ"] = ("25%",)
    fake._mutes["X EQ"] = True

    recovered = _make_eq(tmp_path, fake, conf_exists=True)

    assert recovered.ensure_sink([0] * 10) is True
    state = recovered._route_state()
    assert state["volume"] == "25%"
    assert state["muted"] is True
    assert state["physical_volumes"] == ["40%"]
    assert state["physical_muted"] is False


def test_upgrade_without_journal_captures_live_eq_before_restart(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "X EQ": "25%",
    })
    fake._default = "X EQ"
    fake._link_target = "alsa_speaker"
    fake._mutes["X EQ"] = True
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    run = eq._runner

    def reset_eq_controls_on_restart(argv, timeout=8):
        result = run(argv, timeout)
        if argv == ["systemctl", "--user", "restart", "filter-chain.service"]:
            fake._volumes["X EQ"] = "100%"
            fake._volume_channels["X EQ"] = ("100%",)
            fake._mutes["X EQ"] = False
        return result

    eq._runner = reset_eq_controls_on_restart

    assert eq.ensure_sink([0] * 10) is True
    assert fake._volumes["X EQ"] == "25%"
    assert fake._mutes["X EQ"] is True
    assert eq._route_state()["volume"] == "25%"
    assert eq._route_state()["muted"] is True


def test_journal_only_teardown_restores_last_active_user_state(tmp_path):
    fake = _FakeRunner(downstream_vol="100%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    Path(eq._pending_path()).write_text(json.dumps({
        "sink": "alsa_speaker",
        "volume": "25%",
        "phase": "active",
        "muted": True,
        "physical_volumes": ["40%"],
        "physical_muted": False,
        "pending_restores": [],
    }))

    assert eq.teardown() is True
    assert fake._volumes["alsa_speaker"] == "25%"
    assert fake._mutes["alsa_speaker"] is True
    assert not Path(eq._pending_path()).exists()


def test_fresh_teardown_restores_owned_sink_after_external_default_change(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "100%",
        "bluez_output.headset": "65%",
        "X EQ": "25%",
    })
    fake._default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    Path(eq._pending_path()).write_text(json.dumps({
        "sink": "alsa_speaker",
        "volume": "25%",
        "phase": "active",
        "muted": False,
        "physical_volumes": ["40%"],
        "physical_muted": True,
        "pending_restores": [],
    }))

    assert eq.teardown() is True
    assert fake._default == "bluez_output.headset"
    assert fake._volumes["alsa_speaker"] == "40%"
    assert fake._mutes["alsa_speaker"] is True
    assert not Path(eq._pending_path()).exists()


def test_fresh_teardown_transfers_state_when_owned_sink_is_already_default(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "100%",
        "X EQ": "25%",
    })
    fake._default = "alsa_speaker"
    fake._mutes["X EQ"] = True
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tIDLE\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    Path(eq._pending_path()).write_text(json.dumps({
        "sink": "alsa_speaker",
        "volume": "40%",
        "phase": "active",
        "muted": False,
        "physical_volumes": ["40%"],
        "physical_muted": False,
        "pending_restores": [],
    }))

    assert eq.teardown() is True
    assert fake._volumes["alsa_speaker"] == "25%"
    assert fake._mutes["alsa_speaker"] is True
    assert not Path(eq._pending_path()).exists()


def test_fresh_teardown_retains_unplugged_owned_sink_until_replug(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "100%",
        "bluez_output.headset": "65%",
        "X EQ": "25%",
    })
    fake._default = "bluez_output.headset"
    fake._sinks = (
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    Path(eq._pending_path()).write_text(json.dumps({
        "sink": "alsa_speaker",
        "volume": "25%",
        "phase": "active",
        "muted": False,
        "physical_volumes": ["40%"],
        "physical_muted": True,
        "pending_restores": [],
    }))

    assert eq.teardown() is False
    assert eq._route_state()["pending_restores"] == [{
        "sink": "alsa_speaker",
        "volumes": ["40%"],
        "muted": True,
    }]

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
    )
    eq._monotonic = lambda: 100.0

    assert eq.teardown() is True
    assert fake._volumes["alsa_speaker"] == "40%"
    assert fake._mutes["alsa_speaker"] is True
    assert not Path(eq._pending_path()).exists()


def test_fresh_eq_teardown_retains_unplugged_link_target_until_replug(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "100%",
        "bluez_output.headset": "65%",
        "X EQ": "25%",
    })
    fake._default = "X EQ"
    fake._link_target = "alsa_speaker"
    fake._sinks = (
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    Path(eq._pending_path()).write_text(json.dumps({
        "sink": "alsa_speaker",
        "volume": "25%",
        "phase": "active",
        "muted": False,
        "physical_volumes": ["40%"],
        "physical_muted": True,
        "pending_restores": [],
    }))

    assert eq.teardown() is False
    assert fake._default == "bluez_output.headset"
    assert eq._route_state()["pending_restores"][0]["sink"] == "alsa_speaker"

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
    )
    eq._monotonic = lambda: 100.0

    assert eq.teardown() is True
    assert fake._volumes["alsa_speaker"] == "40%"
    assert fake._mutes["alsa_speaker"] is True
    assert not Path(eq._pending_path()).exists()


def test_route_handoff_recovers_after_crash_before_new_journal(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._default = "bluez_output.headset"
    fake._configured_default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    persist = eq._persist_route_state

    def crash_before_new_journal(downstream, *args):
        if downstream == "bluez_output.headset":
            raise RuntimeError("process terminated")
        return persist(downstream, *args)

    eq._persist_route_state = crash_before_new_journal

    try:
        eq.ensure_sink([0] * 10)
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected simulated process termination")

    assert fake._volumes["alsa_speaker"] == "100%"
    assert eq._route_state()["sink"] == "alsa_speaker"

    recovered = _make_eq(tmp_path, fake, conf_exists=True)

    assert recovered.ensure_sink([0] * 10) is True
    assert fake._volumes["alsa_speaker"] == "40%"
    assert recovered._route_state()["sink"] == "bluez_output.headset"
    assert recovered._route_state()["physical_volumes"] == ["65%"]


def test_eq_default_route_handoff_journals_target_before_pin(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake._configured_default = "bluez_output.headset"
    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tIDLE\n"
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    persist = eq._persist_route_state

    def crash_after_target_pin(
        downstream,
        volume,
        phase,
        muted,
        physical_volumes,
        physical_muted,
        **options,
    ):
        if downstream == "bluez_output.headset" and phase == "active":
            raise RuntimeError("process terminated")
        return persist(
            downstream,
            volume,
            phase,
            muted,
            physical_volumes,
            physical_muted,
            **options,
        )

    eq._persist_route_state = crash_after_target_pin

    try:
        eq.ensure_sink([0] * 10)
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected simulated process termination")

    state = eq._route_state()
    assert state["sink"] == "bluez_output.headset"
    assert state["phase"] == "prepared"
    assert state["physical_volumes"] == ["65%"]

    recovered = _make_eq(tmp_path, fake, conf_exists=True)

    assert recovered.ensure_sink([0] * 10) is True
    assert recovered._route_state()["physical_volumes"] == ["65%"]


def test_hot_unplug_restore_survives_retry_exhaustion_and_replug(tmp_path):
    fake = _FakeRunner(downstream_vol={
        "alsa_speaker": "40%",
        "bluez_output.headset": "65%",
    })
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True

    fake._default = "bluez_output.headset"
    fake._configured_default = "bluez_output.headset"
    fake._sinks = (
        "2\tbluez_output.headset\tPipeWire\t...\tRUNNING\n"
        "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    )
    assert eq.ensure_sink([0] * 10) is True
    assert eq._route_state()["pending_restores"] == [{
        "sink": "alsa_speaker",
        "volumes": ["40%"],
        "muted": False,
    }]

    now = {"value": 100.0}
    eq._monotonic = lambda: now["value"]
    assert eq.teardown() is False
    for _attempt in range(4):
        now["value"] += 20
        assert eq.teardown() is False

    fake._sinks = (
        "1\talsa_speaker\tPipeWire\t...\tRUNNING\n"
        "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
    )
    now["value"] += 20

    assert eq.teardown() is True
    assert fake._volumes["alsa_speaker"] == "40%"
    assert fake._mutes["alsa_speaker"] is False
    assert not Path(eq._pending_path()).exists()


_PW_LINK = """effect_output.pdc_eq:output_FL
  |-> alsa_loopback_device.alsa_output.pci-0000_c2_00.6.analog-stereo:playback_FL
effect_output.pdc_eq:output_FR
  |-> alsa_loopback_device.alsa_output.pci-0000_c2_00.6.analog-stereo:playback_FR
alsa_output.pci-0000_c2_00.6.analog-stereo:playback_FL
  |<- alsa_loopback_stream.alsa_output.pci-0000_c2_00.6.analog-stereo:output_FL
some_unrelated_node:port
  |-> another_unrelated:in
"""


def test_link_reaches_requires_the_eq_output_to_reach_the_expected_sink():
    assert not _link_reaches(
        _PW_LINK.replace("playback_FR", "playback_FL"), "effect_output.pdc_eq",
        "alsa_loopback_device.alsa_output.pci-0000_c2_00.6.analog-stereo",
    )
    assert _link_reaches(
        _PW_LINK,
        "effect_output.pdc_eq",
        "alsa_loopback_device.alsa_output.pci-0000_c2_00.6.analog-stereo",
    )
    assert not _link_reaches(_PW_LINK, "effect_output.pdc_eq", "bluez_output.headset")


def test_linked_downstream_returns_only_a_current_physical_candidate():
    candidates = [
        "alsa_loopback_device.alsa_output.pci-0000_c2_00.6.analog-stereo",
        "bluez_output.headset",
    ]

    assert _linked_downstream(_PW_LINK, "effect_output.pdc_eq", candidates) == candidates[0]
    assert _linked_downstream(_PW_LINK, "effect_output.pdc_eq", [candidates[1]]) is None


def test_relevant_links_keeps_eq_and_hardware_drops_noise():
    out = _relevant_links(_PW_LINK)
    assert "effect_output.pdc_eq" in out
    assert "alsa_output.pci-0000_c2_00.6" in out
    assert "loopback" in out
    assert "some_unrelated_node" not in out
    assert "|-> alsa_loopback_device" in out


def test_relevant_links_empty_and_capped():
    assert _relevant_links("") == ""
    assert _relevant_links(None) == ""
    big = "\n".join("alsa_output.sink%d:port" % i for i in range(5000))
    assert len(_relevant_links(big, cap=500)) == 500


def _root_session_eq(monkeypatch):
    account = types.SimpleNamespace(
        pw_uid=1000, pw_gid=1000, pw_dir="/home/deck", pw_shell="/bin/bash"
    )
    monkeypatch.setattr(pipewire.os, "geteuid", lambda: 0)
    monkeypatch.setattr(pipewire.pwd, "getpwuid", lambda uid: account)
    monkeypatch.setattr(pipewire.os, "getgrouplist", lambda user, gid: [1000, 998])
    monkeypatch.setattr("pdc_platform.user_session.resolve_bin", lambda name: f"/usr/bin/{name}")
    eq = PipeWireEq(name="X")
    eq._session = (1000, "/run/user/1000", "deck")
    return eq


def test_root_session_commands_drop_privileges_without_a_login_session(monkeypatch):
    eq = _root_session_eq(monkeypatch)
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return types.SimpleNamespace(stdout="alsa_output.speaker\n")

    monkeypatch.setattr(pipewire.subprocess, "run", fake_run)

    assert eq._run(["pactl", "get-default-sink"]) == "alsa_output.speaker"

    cmd, kwargs = calls[0]
    assert cmd == ["/usr/bin/pactl", "get-default-sink"]
    assert all("runuser" not in part for part in cmd)
    assert kwargs["user"] == 1000
    assert kwargs["group"] == 1000
    assert kwargs["extra_groups"] == [1000, 998]
    env = kwargs["env"]
    assert env["XDG_RUNTIME_DIR"] == "/run/user/1000"
    assert env["DBUS_SESSION_BUS_ADDRESS"] == "unix:path=/run/user/1000/bus"
    assert env["HOME"] == "/home/deck"
    assert env["USER"] == env["LOGNAME"] == "deck"


def test_root_test_tone_drops_privileges_without_a_login_session(monkeypatch):
    eq = _root_session_eq(monkeypatch)
    calls = []

    def fake_popen(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return types.SimpleNamespace(pid=4242, poll=lambda: None)

    monkeypatch.setattr(pipewire.subprocess, "Popen", fake_popen)

    eq.start_test("/tmp/tone.wav")

    cmd, kwargs = calls[0]
    assert cmd[0] == "/usr/bin/sh"
    assert all("runuser" not in part for part in cmd)
    assert (kwargs["user"], kwargs["group"]) == (1000, 1000)
    assert kwargs["env"]["PDC_TEST_WAV"] == "/tmp/tone.wav"


def test_unprivileged_session_commands_keep_the_current_identity(monkeypatch):
    eq = _root_session_eq(monkeypatch)
    monkeypatch.setattr(pipewire.os, "geteuid", lambda: 1000)
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(kwargs)
        return types.SimpleNamespace(stdout="")

    monkeypatch.setattr(pipewire.subprocess, "run", fake_run)

    eq._run(["pactl", "info"])

    assert "user" not in calls[0]
    assert "extra_groups" not in calls[0]


def test_volume_writes_that_change_nothing_stay_out_of_the_diary(tmp_path):
    import journal
    from audio import pipewire

    written = []

    class Diary:
        def write(self, *args, **fields):
            written.append((args, fields))

    journal.active = Diary()
    try:
        pipewire._journal_sink_write("volume", "eq", ("100%", "100%"), ("100%",), ("100%", "100%"), "pin")
        pipewire._journal_sink_write("mute", "eq", False, False, False, "pin")
        pipewire._journal_sink_write("volume", "eq", ("30%", "30%"), ("100%",), ("100%", "100%"), "ensure_sink")
        pipewire._journal_sink_write("volume", "eq", ("30%",), ("100%",), ("30%",), "ensure_sink")
    finally:
        journal.active = None
    assert [fields["by"] for _args, fields in written] == ["ensure_sink", "ensure_sink"]


def test_a_default_readback_that_times_out_after_a_restart_is_retried(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._emulated = True
    stalled = {"reads": 3}
    run = eq._runner

    def stalling(argv, timeout=8):
        if argv == ["pactl", "get-default-sink"] and stalled["reads"]:
            stalled["reads"] -= 1
            run(["pactl", "set-default-sink", "X EQ"], timeout)
            return ""
        return run(argv, timeout)

    eq._runner = stalling

    assert eq._set_default_confirmed("X EQ", "alsa_speaker") is True
    assert eq._default_failure is None


def test_a_default_that_never_reads_back_still_fails_within_the_budget(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._emulated = True
    now = {"value": 0.0}
    eq._monotonic = lambda: now["value"]
    run = eq._runner

    def silent(argv, timeout=8):
        now["value"] += 0.5
        if argv == ["pactl", "get-default-sink"]:
            return ""
        return run(argv, timeout)

    eq._runner = silent

    assert eq._set_default_confirmed("X EQ", "alsa_speaker") is False
    assert eq._default_failure == {"reason": "default_readback_missing", "current": None}
    assert now["value"] <= 21.0


def test_slow_process_spawns_do_not_eat_the_default_confirmation_budget(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._emulated = True
    now = {"value": 0.0}
    eq._monotonic = lambda: now["value"]
    eq._sleep = lambda delay: now.__setitem__("value", now["value"] + delay)
    run = eq._runner
    reads = {"n": 0}

    def emulated(argv, timeout=8):
        now["value"] += 1.1
        if argv == ["pactl", "get-default-sink"]:
            reads["n"] += 1
            if reads["n"] <= 2:
                return "alsa_speaker"
        return run(argv, timeout)

    eq._runner = emulated

    assert eq._set_default_confirmed("X EQ", "alsa_speaker") is True
    assert now["value"] < 20.0


def test_a_stalled_pulse_on_a_native_host_fails_as_fast_as_before(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._emulated = False
    now = {"value": 0.0}
    eq._monotonic = lambda: now["value"]
    eq._sleep = lambda delay: now.__setitem__("value", now["value"] + delay)

    def stalled(argv, timeout=8):
        now["value"] += 1.0
        fake.calls.append(argv)
        return ""

    eq._runner = stalled

    assert eq._set_default_confirmed("X EQ", "alsa_speaker") is False
    assert eq._default_failure == {"reason": "default_readback_missing", "current": None}
    assert fake.calls.count(["pactl", "set-default-sink", "X EQ"]) == 1
    assert now["value"] <= 2.5


def test_timeouts_never_count_as_spawn_cost_even_when_emulated(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._emulated = True
    now = {"value": 0.0}
    eq._monotonic = lambda: now["value"]
    eq._sleep = lambda delay: now.__setitem__("value", now["value"] + delay)

    def stalled(argv, timeout=8):
        now["value"] += 1.0
        return ""

    eq._runner = stalled

    assert eq._set_default_confirmed("X EQ", "alsa_speaker") is False
    assert now["value"] <= 9.5


def test_emulated_timeouts_after_answered_slow_calls_still_get_another_attempt(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._emulated = True
    eq._spawn_cost = 1.1
    now = {"value": 0.0}
    eq._monotonic = lambda: now["value"]
    eq._sleep = lambda delay: now.__setitem__("value", now["value"] + delay)
    run = eq._runner
    calls = {"n": 0}

    def stalls_then_answers(argv, timeout=8):
        calls["n"] += 1
        now["value"] += 1.1
        if argv == ["pactl", "get-default-sink"] and 2 <= calls["n"] <= 8:
            run(["pactl", "set-default-sink", "X EQ"], timeout)
            return ""
        return run(argv, timeout)

    eq._runner = stalls_then_answers

    assert eq._set_default_confirmed("X EQ", "alsa_speaker") is True
    assert now["value"] < 20.0


@pytest.mark.parametrize("conf_exists", [True, False])
def test_teardown_retry_preserves_volume_after_handoff_with_unplugged_route(tmp_path, conf_exists):
    report = json.loads((Path(__file__).parent / "data/audio_teardown_volume.json").read_text())
    sink = report["sink"]
    writes = [event for event in report["events"] if event["m"] == "volume"]
    fake = _FakeRunner(downstream_vol={sink: "100%", "X EQ": writes[0]["after"][0]})
    fake._default = "X EQ" if conf_exists else sink
    fake._link_target = sink
    fake._mutes["X EQ"] = True
    fake._sinks = f"1\t{sink}\tPipeWire\t...\tRUNNING\n"
    if conf_exists:
        fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    eq = _make_eq(tmp_path, fake, conf_exists=conf_exists)
    Path(eq._pending_path()).write_text(json.dumps({
        "sink": sink,
        "volume": writes[0]["after"][0],
        "phase": "active",
        "muted": True,
        "physical_volumes": ["100%", "100%"],
        "physical_muted": False,
        "pending_restores": [{"sink": "bluez_output.headset", "volumes": ["68%", "68%"], "muted": False}],
    }))
    now = {"value": writes[0]["t"]}
    eq._monotonic = lambda: now["value"]

    assert eq.teardown() is False
    assert fake._default == sink
    assert fake._volumes[sink] == writes[0]["after"][0]

    for event in writes[1:]:
        now["value"] = event["t"]
        fake._volume_channels[sink] = tuple(event["before"])
        fake._volumes[sink] = event["before"][0]
        fake._mutes[sink] = False
        calls = len(fake.calls)
        assert eq.teardown() is False
        assert fake._volumes[sink] == event["before"][0]
        assert fake._mutes[sink] is False
        assert not any(
            call[:2] in (["pactl", "set-sink-volume"], ["pactl", "set-sink-mute"])
            and call[2] == sink
            for call in fake.calls[calls:]
        )

    recovered = _make_eq(tmp_path, fake, conf_exists=False)
    recovered._monotonic = lambda: now["value"] + 120
    assert recovered.teardown() is False
    assert fake._volumes[sink] == writes[-1]["before"][0]
    assert fake._mutes[sink] is False

    connected_sinks = fake._sinks
    fake._sinks = ""
    assert recovered.teardown() is False
    fake._sinks = connected_sinks + "2\tbluez_output.headset\tPipeWire\t...\tIDLE\n"
    assert recovered.teardown() is True
    assert fake._volumes["bluez_output.headset"] == "68%"
    assert fake._volumes[sink] == writes[-1]["before"][0]
    assert fake._mutes[sink] is False
    assert not Path(eq._pending_path()).exists()


def test_surround_link_failure_reports_mono_bluetooth_without_address(tmp_path):
    fake = _FakeRunner()
    fake._default = "input.virtual-surround-sound"
    fake._sinks = (
        "64\tinput.virtual-surround-sound\tPipeWire\tfloat32le 8ch 48000Hz\tSUSPENDED\n"
        "685\tbluez_output.headset.1\tPipeWire\ts16le 1ch 16000Hz\tSUSPENDED\n"
    )
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    links = "effect_output.pdc_eq:output_MONO\n  |-> bluez_output.headset.1:playback_MONO"
    eq._runner = lambda argv, timeout=8: links if argv == ["pw-link", "-l"] else fake(argv, timeout)
    assert not eq.ensure_sink([0] * 10)
    result = eq.apply_diagnostics()
    assert result["mono_bluetooth_link"] and result["bypass_confirmed"]
    assert "headset" not in str(result)
    eq._record_apply(False, "target_link_retry_exhausted")
    assert eq.apply_diagnostics()["mono_bluetooth_link"]


def test_legacy_releasing_marker_accepts_boosted_surround_readback(tmp_path):
    fake = _FakeRunner()
    sink = fake._default
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    fake._volume_channels[sink] = ("125%",) * 8
    assert eq._persist_route_state(sink, "125%", "releasing", False, ["100%"] * 8, False, release_config=False)
    assert eq.teardown()
    assert not fake.volume_sets(sink)


@pytest.mark.parametrize("handoff", ["pin", "switch", "replug"])
def test_surround_profile_can_switch_to_stereo_under_the_same_name(tmp_path, handoff):
    fake = _FakeRunner()
    sink = fake._default
    fake._volume_channels[sink] = ("100%", "100%", "120%", "100%", "80%", "80%", "90%", "90%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10)
    fake._volume_channels[sink] = ("70%", "70%")
    fake._volume_channels["X EQ"] = ("45%", "45%")

    def stereo(argv, timeout=8):
        if argv[:3] == ["pactl", "set-sink-volume", sink]:
            if len(argv) > 5:
                return ""
            if len(argv) == 4:
                argv = [*argv, argv[-1]]
        return fake(argv, timeout)

    eq._runner = stereo
    if handoff != "pin":
        fake._mutes[sink] = True
        state = eq._route_state()
        if handoff == "replug":
            fake._sinks = "2\tother\tPipeWire\t...\tRUNNING\n"
            assert eq._restore_previous_route_state(state, "other")
            assert eq._pending_restores
            assert eq._restore_pending_routes({sink})
            assert not eq._pending_restores
        else:
            assert eq._restore_previous_route_state(state, "other")
        assert eq._sink_volume_pcts(sink) == ("70%", "70%")
        assert fake._mutes[sink] is True
        return
    assert eq._pin_downstream(sink, 0)
    assert eq._sink_volume_pcts(sink) == ("100%", "100%")
    assert eq._route_state()["physical_volumes"] == ["70%", "70%"]
    assert eq.teardown()
    assert eq._sink_volume_pcts(sink) == ("45%", "45%")


def test_stereo_profile_can_expand_to_surround_before_pin(tmp_path):
    fake = _FakeRunner()
    sink = fake._default
    fake._volume_channels[sink] = ("60%", "60%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10)
    levels = ("70%", "70%", "84%", "70%", "56%", "56%", "63%", "63%")
    fake._volume_channels[sink] = levels
    fake._mutes[sink] = True
    fake._volume_channels["X EQ"] = ("37%", "37%")
    assert eq._pin_downstream(sink, 0)
    assert eq.eq_volume() == eq._route_state()["volume"] == "37%"
    assert eq._route_state()["physical_volumes"] == list(levels)
    assert eq._route_state()["physical_muted"]
    assert eq._sink_volume_pcts(sink) == ("83%", "83%", "100%", "83%", "67%", "67%", "75%", "75%")
    assert eq._restore_previous_route_state(eq._route_state(), "other")
    assert eq._sink_volume_pcts(sink) == levels and fake._mutes[sink]


def test_surround_unchanged_boost_below_center_peak_does_not_drift(tmp_path):
    fake = _FakeRunner()
    sink = fake._default
    original = ("100%", "100%", "120%", "87%")
    fake._volume_channels[sink] = original
    for _ in range(3):
        eq = _make_eq(tmp_path, fake, conf_exists=False)
        assert eq.ensure_sink([0] * 10)
        fake._volume_channels["X EQ"] = ("110%", "110%")
        assert eq.teardown()
        assert eq._sink_volume_pcts(sink) == original


@pytest.mark.parametrize("master", [125, 120, 45, 5, 0])
def test_virtual_surround_keeps_channel_trim_through_eq_and_release(tmp_path, master):
    # RC71L, PDC-M4XB: custom center, rear and side levels on the virtual sink.
    sink = "input.virtual-surround-sound"
    levels = (100, 100, 120, 100, 80, 80, 90, 90)
    original = tuple(f"{level}%" for level in levels)
    fake = _FakeRunner()
    fake._default = sink
    fake._sinks = f"64\t{sink}\tPipeWire\tfloat32le 8ch 48000Hz\tSUSPENDED\n"
    fake._volume_channels[sink] = original
    for previous, level in ((100, master), (master, master), (master, 50)):
        eq = _make_eq(tmp_path, fake, conf_exists=False)
        assert eq.ensure_sink([0] * 10)
        assert eq.eq_volume() == f"{previous}%"
        if previous <= 100:
            assert eq._sink_volume_pcts(sink) == original
        else:
            assert max(int(v[:-1]) for v in eq._sink_volume_pcts(sink)) <= 100
        fake._volume_channels["X EQ"] = (f"{level}%",) * 2
        assert eq.teardown()
        if previous > 100:
            assert eq._sink_volume_pcts(sink)[2] == f"{level}%"
        else:
            scale = level / 100 if level <= 100 else max(level, 120) / 120
            assert eq._sink_volume_pcts(sink) == tuple(f"{round(v * scale)}%" for v in levels)


@pytest.mark.parametrize("cache_failure", [True, False])
def test_surround_interrupted_release_confirms_exact_write(tmp_path, cache_failure):
    fake = _FakeRunner()
    sink = fake._default
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    levels = ["100%", "100%", "120%", "87%"]
    fake._volume_channels[sink] = tuple(levels)
    assert eq._transfer_volume(sink, "120%", {"sink": sink, "physical_volumes": levels})
    assert eq._persist_route_state(sink, "50%", "active", False, levels, False)
    write = eq._write_entry

    def interrupt(path, text):
        if path.endswith(".channels") and cache_failure or json.loads(text).get("phase") == "released":
            return False
        return write(path, text)

    eq._write_entry = interrupt
    assert not eq.teardown()
    assert eq._sink_volume_pcts(sink) == ("42%", "42%", "50%", "36%")
    writes = len(fake.volume_sets(sink))
    assert _make_eq(tmp_path, fake, conf_exists=False).teardown()
    assert len(fake.volume_sets(sink)) == writes


def test_surround_reference_failure_still_returns_audio_to_output(tmp_path):
    fake = _FakeRunner()
    sink = fake._default
    fake._volume_channels[sink] = ("100%", "100%", "120%", "80%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10)
    fake._volume_channels["X EQ"] = ("45%", "45%")
    write = eq._write_entry
    eq._write_entry = lambda path, text: not path.endswith(".channels") and write(path, text)
    assert eq.teardown()
    assert fake._default == sink
    assert eq._sink_volume_pcts(sink) == ("45%", "45%", "54%", "36%")


def test_balance_pin_never_temporarily_restores_the_attenuated_channel(tmp_path):
    report = json.loads((Path(__file__).parent / "data/audio_balance_pin.json").read_text())
    sink = report["sink"]
    for case in report["cases"]:
        before = tuple(case["events"][0]["before"])
        target = case["events"][-1]["requested"]
        fake = _FakeRunner(downstream_vol={sink: before[0]})
        fake._volume_channels[sink] = before
        fake._mutes[sink] = True
        eq = _make_eq(tmp_path, fake, conf_exists=False)

        for _ in range(2):
            checkpoint = len(fake.calls)
            assert eq._pin_downstream(sink, case["balance"]) is True
            requests = [call[3:] for call in fake.calls[checkpoint:]
                        if call[:3] == ["pactl", "set-sink-volume", sink]]
            assert requests == [target]
            assert eq._sink_volume_pcts(sink) == tuple(target)
            assert eq._downstream_volumes[sink] == before
            assert eq._downstream_mutes[sink] is True
            assert fake._mutes[sink] is False


def test_cancelled_balance_pin_keeps_mute_and_the_owned_restore_snapshot(tmp_path):
    report = json.loads((Path(__file__).parent / "data/audio_balance_pin.json").read_text())
    case = report["cases"][0]
    sink = report["sink"]
    before = tuple(case["events"][0]["before"])
    fake = _FakeRunner(downstream_vol={sink: before[0]})
    fake._volume_channels[sink] = before
    fake._mutes[sink] = True
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    run = eq._runner

    def cancel_before_unmute(argv, timeout=8):
        if argv[:3] == ["pactl", "set-sink-mute", sink]:
            raise asyncio.CancelledError
        return run(argv, timeout)

    eq._runner = cancel_before_unmute
    with pytest.raises(asyncio.CancelledError):
        eq._pin_downstream(sink, case["balance"])
    assert eq._sink_volume_pcts(sink) == tuple(case["events"][-1]["requested"])
    assert fake._mutes[sink] is True
    assert eq._downstream_volumes[sink] == before
    assert eq._downstream_mutes[sink] is True


@pytest.mark.parametrize("default", ["X EQ", "alsa_speaker"])
@pytest.mark.parametrize("failed_phase", ["releasing", "released"])
@pytest.mark.parametrize("restart", [False, True])
def test_teardown_marker_write_failure_recovers_without_reviving_old_volume(tmp_path, default, failed_phase, restart):
    fake = _FakeRunner(downstream_vol={"alsa_speaker": "100%", "X EQ": "65%"})
    fake._default = default
    fake._mutes["X EQ"] = True
    fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    marker = Path(eq._pending_path())
    marker.write_text(json.dumps({
        "sink": "alsa_speaker", "volume": "40%", "phase": "active", "muted": False,
        "physical_volumes": ["100%", "100%"], "physical_muted": False, "pending_restores": [],
    }))
    write = eq._write_entry

    def reject_phase(path, text):
        if path == str(marker) and json.loads(text)["phase"] == failed_phase:
            return False
        return write(path, text)

    eq._write_entry = reject_phase
    assert eq.teardown() is False
    if failed_phase == "releasing":
        assert fake.volume_sets("alsa_speaker") == []
        assert fake._mutes.get("alsa_speaker", False) is False
        assert Path(eq._conf_path()).exists()
    else:
        assert fake._volumes["alsa_speaker"] == "65%"
        assert fake._mutes["alsa_speaker"] is True
        fake._volumes["alsa_speaker"] = "77%"
        fake._volume_channels["alsa_speaker"] = ("77%",)
        fake._mutes["alsa_speaker"] = False

    eq._write_entry = write
    recovered = _make_eq(tmp_path, fake, conf_exists=False) if restart else eq
    recovered._monotonic = lambda: eq._retry_at + 120
    checkpoint = len(fake.calls)
    assert recovered.teardown() is True
    assert fake._volumes["alsa_speaker"] == ("65%" if failed_phase == "releasing" else "77%")
    assert fake._mutes["alsa_speaker"] is (failed_phase == "releasing")
    assert not marker.exists()
    if failed_phase == "released":
        assert not any(call[:2] in (["pactl", "set-sink-volume"], ["pactl", "set-sink-mute"])
                       and call[2] == "alsa_speaker" for call in fake.calls[checkpoint:])


@pytest.mark.parametrize("default,cut", [
    ("X EQ", "volume"), ("X EQ", "mute"), ("X EQ", "default"),
    ("alsa_speaker", "volume"), ("alsa_speaker", "mute"),
])
def test_teardown_interrupted_handoff_recovers_current_eq_state(tmp_path, default, cut):
    class Interrupted(BaseException):
        pass

    fake = _FakeRunner(downstream_vol={"alsa_speaker": "100%", "X EQ": "65%"})
    fake._default = default
    fake._mutes["X EQ"] = True
    fake._sinks += "3\tX EQ\tPipeWire\t...\tRUNNING\n"
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    marker = Path(eq._pending_path())
    marker.write_text(json.dumps({
        "sink": "alsa_speaker", "volume": "40%", "phase": "active", "muted": False,
        "physical_volumes": ["100%", "100%"], "physical_muted": False, "pending_restores": [],
    }))
    command = {"volume": "set-sink-volume", "mute": "set-sink-mute", "default": "set-default-sink"}[cut]

    def interrupt(argv, timeout=8):
        value = fake(argv, timeout)
        if argv[:3] == ["pactl", command, "alsa_speaker"]:
            raise Interrupted
        return value

    eq._runner = interrupt
    with pytest.raises(Interrupted):
        eq.teardown()
    recovered = _make_eq(tmp_path, fake, conf_exists=False)
    assert recovered.teardown() is True
    assert fake._default == "alsa_speaker"
    assert fake._volumes["alsa_speaker"] == "65%"
    assert fake._mutes["alsa_speaker"] is True
    assert not marker.exists()


def test_journal_only_ambiguous_release_preserves_external_values_and_reports_failure(tmp_path):
    fake = _FakeRunner(downstream_vol={"alsa_speaker": "100%"})
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    marker = Path(eq._pending_path())
    marker.write_text(json.dumps({
        "sink": "alsa_speaker", "volume": "40%", "phase": "active", "muted": True,
        "physical_volumes": ["100%", "100%"], "physical_muted": False, "pending_restores": [],
    }))
    write = eq._write_entry
    eq._write_entry = lambda path, text: False if json.loads(text)["phase"] == "released" else write(path, text)
    assert eq.teardown() is False
    fake._volumes["alsa_speaker"] = "77%"
    fake._volume_channels["alsa_speaker"] = ("77%",)
    fake._mutes["alsa_speaker"] = False
    recovered = _make_eq(tmp_path, fake, conf_exists=False)
    checkpoint = len(fake.calls)
    assert recovered.teardown() is False
    assert recovered.apply_diagnostics()["reason"] == "teardown_release_unconfirmed"
    assert fake._volumes["alsa_speaker"] == "77%"
    assert fake._mutes["alsa_speaker"] is False
    assert marker.exists()
    assert not any(call[:2] in (["pactl", "set-sink-volume"], ["pactl", "set-sink-mute"])
                   and call[2] == "alsa_speaker" for call in fake.calls[checkpoint:])


def test_unload_at_any_point_of_the_first_activation_keeps_the_users_volume(tmp_path):
    def attempt(step, folder):
        folder.mkdir()
        fake = _FakeRunner(downstream_vol="11%")
        eq = _make_eq(folder, fake, conf_exists=False)
        calls, threads = [], []

        def unload():
            close = getattr(eq, "close", None)
            if close:
                close()
            eq.teardown()

        def run(argv, timeout=8):
            if threading.current_thread() is main:
                calls.append(argv)
                if len(calls) == step:
                    threads.append(threading.Thread(target=unload))
                    threads[0].start()
                    threads[0].join(0.02)
            return fake(argv, timeout)

        main = threading.current_thread()
        eq._runner = run
        eq.ensure_sink([0] * 10)
        for thread in threads:
            thread.join()
        restarted = _make_eq(folder, fake, conf_exists=(folder / "pdc-eq.conf").exists())
        if not (folder / "pdc-eq.conf").exists():
            assert fake._default == "alsa_speaker"
            assert restarted._sink_volume_pcts("alsa_speaker")[0] == "11%", f"after unload at call {step}"
        assert restarted.ensure_sink([0] * 10)
        assert restarted.eq_volume() == "11%", f"after reload at call {step}"
        return len(calls)

    total = attempt(0, tmp_path / "whole")
    for step in range(1, total + 1):
        attempt(step, tmp_path / str(step))


_TO_EQ = ["pactl", "set-default-sink", "X EQ"]


def _set_level(fake, sink, level, muted=False):
    fake._volume_channels[sink] = (level, level)
    fake._mutes[sink] = muted


@pytest.mark.parametrize("failure", ["default", "service"])
@pytest.mark.parametrize("then", ["retry", "teardown", "reload"])
def test_a_quieter_level_chosen_after_a_failed_first_enable_is_kept(tmp_path, failure, then):
    fake = _FakeRunner("60%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    now = [100.0]
    eq._monotonic = lambda: now[0]
    run, restart = eq._runner, eq._restart
    if failure == "default":
        eq._runner = lambda argv, timeout=8: "" if argv == _TO_EQ else run(argv, timeout)
    else:
        eq._restart = lambda: False
    assert eq.ensure_sink([0] * 10) is False

    _set_level(fake, "alsa_speaker", "20%")
    eq._runner, eq._restart = run, restart
    now[0] += 200
    if then == "reload":
        eq = _make_eq(tmp_path, fake, conf_exists=True)
    if then == "teardown":
        assert eq.teardown() is True
        assert eq._sink_volume_pcts("alsa_speaker")[0] == "20%"
    else:
        assert eq.ensure_sink([0] * 10) is True
        assert eq.eq_volume() == "20%"


@pytest.mark.parametrize("then", ["retry", "teardown"])
def test_the_eq_picked_by_hand_during_a_bypass_keeps_its_level_and_mute(tmp_path, then):
    fake = _FakeRunner("80%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    now = [100.0]
    eq._monotonic = lambda: now[0]
    assert eq.ensure_sink([0] * 10) is True
    fake._link_target = ""
    assert eq.ensure_sink([0] * 10) is False
    assert eq._route_state()["phase"] == "bypassed"

    fake._default = fake._configured_default = "X EQ"
    _set_level(fake, "X EQ", "20%", muted=True)
    fake._link_target = "alsa_speaker"
    now[0] += 200
    if then == "retry":
        assert eq.ensure_sink([0] * 10) is True
        assert (eq.eq_volume(), fake._mutes["X EQ"]) == ("20%", True)
    else:
        assert eq.teardown() is True
        assert (eq._sink_volume_pcts("alsa_speaker")[0], fake._mutes["alsa_speaker"]) == ("20%", True)


@pytest.mark.parametrize("chosen, expected", [("10%", "10%"), (None, "41%")])
@pytest.mark.parametrize("then", ["retry", "teardown", "reload", "reload-teardown"])
def test_an_unconfirmed_switch_never_raises_the_volume(tmp_path, chosen, expected, then):
    fake = _FakeRunner("41%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    now = [100.0]
    eq._monotonic = lambda: now[0]
    assert eq.ensure_sink([0] * 10) is True
    fake._default = "alsa_speaker"
    run, lost = eq._runner, []

    def silent_after_switch(argv, timeout=8):
        if argv[:2] == ["pactl", "set-default-sink"]:
            lost.append(True)
        return "" if lost and argv == ["pactl", "get-default-sink"] else run(argv, timeout)

    eq._runner = silent_after_switch
    assert eq.ensure_sink([0] * 10) is False
    eq._runner = run
    assert (fake._default, eq.eq_volume(), eq._route_state()["phase"]) == ("X EQ", "100%", "prepared")

    if chosen:
        _set_level(fake, "X EQ", chosen)
    now[0] += 200
    if then.startswith("reload"):
        eq = _make_eq(tmp_path, fake, conf_exists=True)
    if then.endswith("teardown"):
        assert eq.teardown() is True
        assert eq._sink_volume_pcts("alsa_speaker")[0] == expected
    else:
        assert eq.ensure_sink([0] * 10) is True
        assert eq.eq_volume() == expected


def test_unload_retries_a_teardown_that_was_waiting(tmp_path):
    fake = _FakeRunner("40%")
    eq = _make_eq(tmp_path, fake, conf_exists=True)
    assert eq.ensure_sink([0] * 10) is True
    run = eq._runner
    eq._runner = lambda argv, timeout=8: "" if argv == ["pactl", "set-default-sink", "alsa_speaker"] else run(argv, timeout)
    assert eq.teardown() is False
    eq._runner = run

    eq.close()
    assert eq.teardown() is True
    assert fake._default == "alsa_speaker"
    assert not Path(eq._conf_path()).exists()


def _enabled_eq(tmp_path):
    fake = _FakeRunner(downstream_vol="40%")
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake.calls.clear()
    return fake, eq


def test_watcher_probe_spawns_each_read_once(tmp_path):
    fake, eq = _enabled_eq(tmp_path)
    with eq.probe():
        assert eq.is_active() is True
        assert eq.sync_state() is True
        eq.eq_volume()
        assert eq.current_route() == "speaker"
    commands = [tuple(argv) for argv in fake.calls]
    assert len(commands) == len(set(commands))

    fake._default = "alsa_speaker"
    with eq.probe():
        assert eq.is_active() is False


def test_probe_reads_live_again_after_a_write(tmp_path):
    fake, eq = _enabled_eq(tmp_path)
    with eq.probe():
        assert eq.is_default() is True
        eq._runner(["pactl", "set-default-sink", "alsa_speaker"])
        assert eq.is_default() is False
        fake._default = "X EQ"
        assert eq.is_default() is True


def _late(run, fake, read, reads, stale):
    """A sound server on a busy machine: the first `reads` answers to `read` after a restart or write are old."""
    left = {"reads": 0}

    def runner(argv, *args, **kwargs):
        if argv == read[0]:
            left["reads"] = reads
        elif argv == read[1] and left["reads"]:
            left["reads"] -= 1
            fake.calls.append(argv)
            return stale
        return run(argv, *args, **kwargs)

    return runner


def test_a_mute_readback_that_lags_does_not_tear_the_eq_down(tmp_path):
    fake = _FakeRunner()
    fake._mutes["alsa_speaker"] = True
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._exec = _late(fake, fake, (
        ["pactl", "set-sink-mute", "alsa_speaker", "0"], ["pactl", "get-sink-mute", "alsa_speaker"],
    ), 2, "Mute: yes")

    assert eq.ensure_sink([0] * 10) is True, eq.apply_diagnostics()
    assert fake._service_generation == 2


def test_a_volume_readback_that_lags_does_not_tear_the_eq_down(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    eq._exec = _late(fake, fake, (
        ["pactl", "set-sink-volume", "alsa_speaker", "100%"], ["pactl", "get-sink-volume", "alsa_speaker"],
    ), 2, "Volume: front-left: 26214 / 40% / ...")

    assert eq.ensure_sink([0] * 10) is True, eq.apply_diagnostics()


def test_a_filter_that_takes_two_seconds_to_link_is_not_a_failure(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    now = {"t": 0.0, "linked": None}
    eq._sleep = lambda delay: now.__setitem__("t", now["t"] + delay)

    def runner(argv, *args, **kwargs):
        if argv[:3] == ["systemctl", "--user", "restart"]:
            now["linked"] = now["t"] + 2
        if argv == ["pw-link", "-l"] and (now["linked"] is None or now["t"] < now["linked"]):
            return ""
        return fake(argv, *args, **kwargs)

    eq._exec = runner

    assert eq.ensure_sink([0] * 10) is True, eq.apply_diagnostics()


def test_waiting_out_a_backoff_reads_the_audio_graph_once(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    eq._record_apply(False, "target_link_not_confirmed")
    eq._defer_retry((tuple([0] * 10), 0, False, "alsa_speaker"), "link")
    fake.calls.clear()

    assert eq.ensure_sink([0] * 10) is False
    assert eq.apply_diagnostics()["reason"] == "service_restart_backoff"
    assert len(fake.calls) == len({tuple(call) for call in fake.calls})


def test_asking_again_for_the_eq_already_applied_only_reads(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    fake.calls.clear()

    assert eq.ensure_sink([0] * 10) is True
    assert eq.apply_diagnostics() == {"ok": True, "downstream": "alsa_speaker", "unchanged": True}
    assert all(pipewire._is_read(call) for call in fake.calls)
    assert len(fake.calls) == len({tuple(call) for call in fake.calls})


@pytest.mark.parametrize("disturb, restored", [
    (lambda fake: fake._volumes.update(alsa_speaker="30%") or fake._volume_channels.pop("alsa_speaker"),
     lambda fake: fake._volumes["alsa_speaker"] == "100%"),
    (lambda fake: fake._mutes.update(alsa_speaker=True), lambda fake: fake._mutes["alsa_speaker"] is False),
    (lambda fake: setattr(fake, "_default", "alsa_speaker"), lambda fake: fake._default == "X EQ"),
])
def test_asking_again_repairs_what_something_else_changed(tmp_path, disturb, restored):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    disturb(fake)

    assert eq.ensure_sink([0] * 10) is True
    assert restored(fake)


def test_a_new_balance_is_written_with_the_same_curve(tmp_path):
    fake = _FakeRunner()
    eq = _make_eq(tmp_path, fake, conf_exists=False)
    assert eq.ensure_sink([0] * 10) is True
    assert eq.ensure_sink([0] * 10, balance=50) is True
    assert fake._volume_channels["alsa_speaker"] != ("100%",)
