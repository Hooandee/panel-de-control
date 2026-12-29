from test_upscalers import APPID, _lsfg_bundle, _service, fake_catalog, proc, steam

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
    assert outdated() == {}
