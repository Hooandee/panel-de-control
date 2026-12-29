import pytest
from test_upscalers import APPID, _lsfg_bundle, _service, fake_catalog, proc, steam
from upscalers import lsfg
from upscalers.service import UpscalerError

PROFILE = {"name": "LSFGVK_PROFILE", "before": None, "applied": "pdc-123"}
HDR = {"name": "DXVK_HDR", "before": None, "applied": "0"}


def _receipt(*env, **extra):
    return {"version": 1, **extra, "env": list(env), "wrappers": {"before": [], "applied": [], "added": []}}


def test_hdr_is_hidden_from_the_game_unless_its_profile_asks_for_it(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    off = service.lsfg_game(APPID, {"multiplier": 2})
    assert (off["env"]["ENABLE_GAMESCOPE_WSI"], off["env"]["DXVK_HDR"]) == ("0", "0")
    assert "hdr" not in off["profile"]
    on = service.lsfg_game(APPID, {**off["profile"], "hdr": True})
    # The session's own variables stand: Steam sets DXVK_HDR only while the screen in use shows HDR.
    assert "ENABLE_GAMESCOPE_WSI" not in on["env"] and "DXVK_HDR" not in on["env"]
    assert on["profile"]["hdr"] is True


def test_status_names_the_games_an_earlier_panel_left_washed_out(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    result = service.lsfg_game(APPID, {"multiplier": 2})

    def outdated():
        return service.lsfg_status()["outdated_launch"]

    # No receipt: Panel never wrote this game's launch options, so there is nothing of its own to rewrite.
    assert outdated() == {}
    config = service.lsfg.config_path
    config.write_text(config.read_text().replace("allow_fp16 = true", "allow_fp16 = false"))
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE))
    assert outdated() == {APPID: result["env"]}
    assert "allow_fp16 = false" in config.read_text()
    # Cut between the note of what it was about to write and Steam's answer.
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE, HDR, pending=True))
    assert outdated() == {APPID: result["env"]}
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE, HDR))
    assert outdated() == {}
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE))
    on = service.lsfg_game(APPID, {**result["profile"], "hdr": True})
    assert outdated() == {}
    # Steam never took the change to HDR: the old variables still hide it.
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE, HDR, pending=True))
    assert outdated() == {APPID: on["env"]}
    service.lsfg_game(APPID, None)
    assert outdated() == {APPID: {}}


def test_a_game_can_be_turned_off_while_another_tool_holds_the_config(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.1.0")
    service.lsfg_game(APPID, {"multiplier": 2})
    # decky-lsfg-vk writes its own format over Panel's file.
    other = "version = 1\n\n[[game]]\nexe = \"decky-lsfg-vk\"\n"
    service.lsfg.config_path.write_text(other)
    before = service.lsfg.status()["profiles"]
    with pytest.raises(UpscalerError, match="lsfg_foreign"):
        service.lsfg_game(APPID, {"multiplier": 3})
    assert service.lsfg.status()["profiles"] == before
    assert service.lsfg_game(APPID, None) == {"env": {}, "profile": None}
    assert service.lsfg.status()["profiles"] == {}
    assert service.lsfg.config_path.read_text() == other


def test_a_game_can_be_turned_off_once_the_layer_is_gone(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.1.0")
    service.lsfg_game(APPID, {"multiplier": 2})
    for name in lsfg.LAYER_FILES:
        (service.lsfg.local / name).unlink()
    service.lsfg.config_path.unlink()
    assert service.lsfg_game(APPID, None)["env"] == {}
    assert not service.lsfg.config_path.exists()


def test_status_names_the_games_left_with_options_for_a_profile_that_is_gone(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.1.0")
    service.lsfg_game(APPID, {"multiplier": 2})
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE, HDR))
    service.lsfg.config_path.write_text("version = 1\n")
    service.lsfg_game(APPID, None)
    assert service.lsfg_status()["outdated_launch"] == {APPID: {}}
    service.set_launch_receipt(APPID, "lsfg", _receipt())
    assert service.lsfg_status()["outdated_launch"] == {}
