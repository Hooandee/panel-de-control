import errno
import os

from cpu.controls import CoreControl, SmtControl, select_boost


def _write(root, rel, val):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(str(val))
    return p


def _make_cpu_tree(root, cores, smt=False):
    """Build a synthetic cpu tree with `cores` physical cores (core_id 0..cores-1).
    cpu0 has NO online node (kernel never lets you offline it). With smt=True each
    core has a second logical cpu (sibling sharing the core_id), all starting online."""
    base = "sys/devices/system/cpu"
    idx = 0
    threads = 2 if smt else 1
    for cid in range(cores):
        for _ in range(threads):
            _write(root, f"{base}/cpu{idx}/topology/core_id", cid)
            if idx != 0:  # cpu0 can't be offlined → no online node
                _write(root, f"{base}/cpu{idx}/online", "1")
            idx += 1


# ---- SMT ----

def test_smt_reads_and_toggles(tmp_path):
    root = str(tmp_path)
    _write(root, "sys/devices/system/cpu/smt/control", "on")
    smt = SmtControl(root=root)
    assert smt.supported is True
    assert smt.enabled() is True
    assert smt.set(False) is True
    assert smt.enabled() is False  # wrote "off"
    assert smt.set(True) is True
    assert smt.enabled() is True


def test_smt_notsupported(tmp_path):
    root = str(tmp_path)
    for value in ("notsupported", "notimplemented", "forceoff"):
        _write(root, "sys/devices/system/cpu/smt/control", value)
        assert SmtControl(root=root).supported is False


def test_controls_the_kernel_refuses_are_not_offered_under_a_fake_root(tmp_path, monkeypatch):
    root = str(tmp_path)
    _make_cpu_tree(root, 4)
    nodes = [
        _write(root, "sys/devices/system/cpu/smt/control", "on"),
        _write(root, "sys/devices/system/cpu/cpufreq/boost", "1"),
    ]
    nodes += [os.path.join(root, f"sys/devices/system/cpu/cpu{index}/online") for index in (1, 2, 3)]
    for node in nodes:
        os.chmod(node, 0o444)
    monkeypatch.setattr(os, "access", lambda *_args, **_kwargs: True)

    smt = SmtControl(root=root)
    assert smt.supported is False
    assert smt.enabled() is True
    assert CoreControl(root=root).supported is False
    assert select_boost(root=root).supported is False


def test_smt_absent(tmp_path):
    smt = SmtControl(root=str(tmp_path))
    assert smt.supported is False
    assert smt.set(False) is False


# ---- Boost: AMD (cpufreq/boost, 1=on) ----

def test_amd_boost(tmp_path):
    root = str(tmp_path)
    _write(root, "sys/devices/system/cpu/cpufreq/boost", "1")
    b = select_boost(root=root)
    assert b.supported is True
    assert b.enabled() is True
    assert b.set(False) is True
    assert b.enabled() is False
    assert b.set(True) is True
    assert b.enabled() is True


# ---- Boost: Intel (intel_pstate/no_turbo, inverted) ----

def test_intel_boost_inverted(tmp_path):
    root = str(tmp_path)
    _write(root, "sys/devices/system/cpu/intel_pstate/no_turbo", "0")  # 0 => boost ON
    b = select_boost(root=root)
    assert b.supported is True
    assert b.enabled() is True  # no_turbo=0
    assert b.set(False) is True  # disable boost -> no_turbo=1
    assert b.enabled() is False
    with open(os.path.join(root, "sys/devices/system/cpu/intel_pstate/no_turbo")) as f:
        assert f.read().strip() == "1"


def test_amd_preferred_over_intel(tmp_path):
    root = str(tmp_path)
    _write(root, "sys/devices/system/cpu/cpufreq/boost", "1")
    _write(root, "sys/devices/system/cpu/intel_pstate/no_turbo", "0")
    b = select_boost(root=root)
    from cpu.controls import AmdBoost
    assert isinstance(b, AmdBoost)


def test_boost_absent_is_null(tmp_path):
    b = select_boost(root=str(tmp_path))
    assert b.supported is False
    assert b.set(True) is False


# ---- Active core count (cpuN/online) ----

def test_core_control_reads_topology(tmp_path):
    root = str(tmp_path)
    _make_cpu_tree(root, cores=4)
    cc = CoreControl(root=root)
    assert cc.supported is True
    assert cc.max_cores == 4
    assert cc.active() == 4


def test_core_control_offlines_and_onlines(tmp_path):
    root = str(tmp_path)
    _make_cpu_tree(root, cores=4)
    cc = CoreControl(root=root)
    assert cc.set(2) is True
    assert cc.active() == 2
    # the two higher cores went offline, cpu0's core stays
    assert cc.set(4) is True
    assert cc.active() == 4


def test_core_control_onlines_offlined_cpus_at_init(tmp_path):
    # A prior core-limit may have left CPUs offline (and the kernel drops their topology
    # → the count collapses). Init must bring every present CPU back online so max_cores
    # is the true hardware max, not a stale offlined subset. _apply_cpu re-applies any
    # saved limit afterwards.
    root = str(tmp_path)
    _make_cpu_tree(root, cores=4)
    base = "sys/devices/system/cpu"
    for i in (2, 3, 4, 5, 6, 7):
        _write(root, f"{base}/cpu{i}/online", "0")
    cc = CoreControl(root=root)
    assert cc.max_cores == 4
    for i in (2, 3, 4, 5, 6, 7):
        assert open(f"{root}/{base}/cpu{i}/online").read().strip() == "1"
    cc.restore_offline()
    assert cc.active() == 2


def test_read_only_core_control_leaves_offline_cpus_alone(tmp_path):
    root = str(tmp_path)
    _make_cpu_tree(root, cores=4)
    online = tmp_path / "sys/devices/system/cpu/cpu2/online"
    online.write_text("0")

    control = CoreControl(root=root, read_only=True)

    assert not control.set(4)
    assert online.read_text() == "0"


def test_read_only_topology_learns_hidden_siblings_and_tracks_external_hotplug(tmp_path):
    base = tmp_path / "sys/devices/system/cpu"
    _write(tmp_path, "sys/devices/system/cpu/present", "0-23")
    _write(tmp_path, "sys/devices/system/cpu/online", "0-11")
    _write(tmp_path, "sys/devices/system/cpu/smt/control", "off")
    for idx in range(24):
        if idx:
            _write(tmp_path, f"sys/devices/system/cpu/cpu{idx}/online", int(idx < 12))
        if idx < 12:
            _write(tmp_path, f"sys/devices/system/cpu/cpu{idx}/topology/core_id", idx)

    control = CoreControl(root=tmp_path, read_only=True)
    assert control.topology() == {
        "cores": None,
        "active_cores": 12,
        "active_threads": 12,
        "core_threads": [{"present": 1, "online": 1}] * 12,
    }
    assert all((base / f"cpu{idx}/online").read_text() == "0" for idx in range(12, 24))

    for idx in range(12, 24):
        _write(tmp_path, f"sys/devices/system/cpu/cpu{idx}/topology/core_id", idx - 12)
        (base / f"cpu{idx}/online").write_text("1")
    (base / "online").write_text("0-23")
    (base / "smt/control").write_text("on")
    assert control.topology() == {
        "cores": 12,
        "active_cores": 12,
        "active_threads": 24,
        "core_threads": [{"present": 2, "online": 2}] * 12,
    }

    online = {0, 2, 12, 17}
    for idx in set(range(24)) - online:
        (base / f"cpu{idx}/topology/core_id").unlink()
        (base / f"cpu{idx}/online").write_text("0")
    (base / "online").write_text("0,2,12,17")
    assert control.topology() == {
        "cores": 12,
        "active_cores": 3,
        "active_threads": 4,
        "core_threads": [
            {"present": 2, "online": count}
            for count in [2, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0]
        ],
    }


def test_read_only_topology_counts_threads_when_core_ids_are_unavailable(tmp_path):
    _write(tmp_path, "sys/devices/system/cpu/present", "0-3")
    _write(tmp_path, "sys/devices/system/cpu/online", "0,2")
    _write(tmp_path, "sys/devices/system/cpu/cpu0/topology/core_id", 0)
    assert CoreControl(tmp_path, read_only=True).topology() == {
        "cores": None,
        "active_cores": None,
        "active_threads": 2,
        "core_threads": None,
    }


def test_core_control_never_offlines_cpu0_core(tmp_path):
    root = str(tmp_path)
    _make_cpu_tree(root, cores=4)
    cc = CoreControl(root=root)
    cc.set(1)             # minimum
    assert cc.active() == 1  # cpu0's core is always kept
    cc.set(0)             # below min clamps to 1, not 0
    assert cc.active() == 1


def test_core_control_counts_smt_core_once(tmp_path):
    root = str(tmp_path)
    _make_cpu_tree(root, cores=4, smt=True)  # 8 logical, 4 physical
    cc = CoreControl(root=root)
    assert cc.max_cores == 4
    assert cc.set(2) is True
    assert cc.active() == 2  # a core with either sibling online counts once


def test_core_control_unsupported_single_core(tmp_path):
    root = str(tmp_path)
    _make_cpu_tree(root, cores=1)
    cc = CoreControl(root=root)
    assert cc.supported is False  # nothing to toggle
    assert cc.set(1) is False


def test_boost_busy_while_the_plugin_loads_is_still_offered(tmp_path, monkeypatch):
    _write(str(tmp_path), "sys/devices/system/cpu/cpufreq/boost", "1")
    opened = os.open

    def busy(path, *args, **kwargs):
        if str(path).endswith("cpufreq/boost"):
            raise OSError(errno.EBUSY, "busy")
        return opened(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", busy)
    assert select_boost(root=str(tmp_path)).supported
