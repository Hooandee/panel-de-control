from test_upscalers import APPID, _lsfg_bundle, _service, fake_catalog, proc, steam

WSI = {"name": "ENABLE_GAMESCOPE_WSI", "before": None, "applied": "0"}


def _receipt(*env):
    return {"version": 1, "env": list(env), "wrappers": {"before": [], "applied": [], "added": []}}


def test_hdr_is_hidden_from_the_game_unless_its_profile_asks_for_it(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    off = service.lsfg_game(APPID, {"multiplier": 2})
    assert (off["env"]["ENABLE_GAMESCOPE_WSI"], off["env"]["DXVK_HDR"]) == ("0", "0")
    assert "hdr" not in off["profile"]
    on = service.lsfg_game(APPID, {**off["profile"], "hdr": True})
    # Without DXVK_HDR: Steam sets it only while the screen in use shows HDR.
    assert on["env"]["ENABLE_GAMESCOPE_WSI"] == "1" and "DXVK_HDR" not in on["env"]
    assert on["profile"]["hdr"] is True


def test_status_names_the_games_an_earlier_panel_left_washed_out(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    profile = service.lsfg_game(APPID, {"multiplier": 2})["profile"]
    # No receipt: Panel never wrote this game's launch options, so there is nothing of its own to rewrite.
    assert service.lsfg_status()["outdated_launch"] == []
    service.set_launch_receipt(APPID, "lsfg", _receipt(WSI))
    assert service.lsfg_status()["outdated_launch"] == [APPID]
    service.set_launch_receipt(APPID, "lsfg", _receipt(WSI, {"name": "DXVK_HDR", "before": None, "applied": "0"}))
    assert service.lsfg_status()["outdated_launch"] == []
    service.set_launch_receipt(APPID, "lsfg", _receipt(WSI))
    service.lsfg_game(APPID, {**profile, "hdr": True})
    assert service.lsfg_status()["outdated_launch"] == []
    service.lsfg_game(APPID, None)
    assert service.lsfg_status()["outdated_launch"] == []


