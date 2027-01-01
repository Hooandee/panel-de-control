import pytest

from hud_v2.sensors import vram_used_gib

_MIB = 1024 * 1024


# An APU with 512 MB reserved keeps the rest of the game's textures in GTT (RC72LA, Cult of the Lamb).
@pytest.mark.parametrize("revision, expected_mib", [(2, 288 + 1817), (3, 288 + 1817), (1, 288), (None, 288)])
def test_vram_counts_shared_memory_only_on_an_apu(tmp_path, revision, expected_mib):
    (tmp_path / "mem_info_vram_used").write_text(f"{288 * _MIB}\n")
    (tmp_path / "mem_info_gtt_used").write_text(f"{1817 * _MIB}\n")
    if revision is not None:
        (tmp_path / "gpu_metrics").write_bytes(bytes([0x80, 0, revision, 0]) + bytes(124))
    assert vram_used_gib(str(tmp_path)) == pytest.approx(expected_mib / 1024)


def test_vram_survives_a_missing_gtt_counter(tmp_path):
    (tmp_path / "mem_info_vram_used").write_text(f"{288 * _MIB}\n")
    (tmp_path / "gpu_metrics").write_bytes(bytes([0x80, 0, 2, 0]))
    assert vram_used_gib(str(tmp_path)) == pytest.approx(288 / 1024)


def test_an_apu_keeps_counting_shared_memory_when_its_table_stops_answering(tmp_path):
    (tmp_path / "mem_info_vram_used").write_text(f"{288 * _MIB}\n")
    (tmp_path / "mem_info_gtt_used").write_text(f"{1817 * _MIB}\n")
    (tmp_path / "gpu_metrics").write_bytes(bytes([0x80, 0, 2, 0]))
    first = vram_used_gib(str(tmp_path))
    (tmp_path / "gpu_metrics").write_bytes(b"")
    assert vram_used_gib(str(tmp_path)) == first
