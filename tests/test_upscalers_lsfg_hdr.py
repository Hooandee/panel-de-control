from test_upscalers import APPID, _lsfg_bundle, _service, fake_catalog, proc, steam

PROFILE = {"name": "LSFGVK_PROFILE", "before": None, "applied": "pdc-123"}
HDR = {"name": "DXVK_HDR", "before": None, "applied": "0"}
WSI_OFF = {"name": "ENABLE_GAMESCOPE_WSI", "before": None, "applied": "0"}
WSI = {**WSI_OFF, "applied": "1"}


def _receipt(*env, **extra):
    return {"version": 1, **extra, "env": list(env), "wrappers": {"before": [], "applied": [], "added": []}}


def test_the_game_shows_its_hdr_unless_its_profile_hides_it(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    on = service.lsfg_game(APPID, {"multiplier": 2})
    assert "hdr" not in on["profile"]
    # Steam sets DXVK_HDR only while the screen in use shows HDR.
    assert on["env"]["ENABLE_GAMESCOPE_WSI"] == "1" and "DXVK_HDR" not in on["env"]
    off = service.lsfg_game(APPID, {**on["profile"], "hdr": False})
    assert (off["env"]["ENABLE_GAMESCOPE_WSI"], off["env"]["DXVK_HDR"]) == ("0", "0")
    # Something inside Proton may turn gamescope's layer off after the launch options.
    assert "VK_LAYER_FROG_gamescope_wsi_x86_64" in on["env"]["VK_LOADER_LAYERS_ENABLE"].split(",")
    assert on["env"]["MESA_VK_WSI_PRESENT_MODE"] == "fifo" and not {"VK_LOADER_LAYERS_ENABLE", "MESA_VK_WSI_PRESENT_MODE"} & off["env"].keys()
    assert off["profile"]["hdr"] is False
    again = service.lsfg_game(APPID, {**off["profile"], "hdr": True})
    assert again["env"] == on["env"] and "hdr" not in again["profile"]


def test_status_names_the_games_an_earlier_panel_left_washed_out(steam, fake_catalog, proc, tmp_path):
    service = _service(steam, fake_catalog, proc)
    service.lsfg.install(_lsfg_bundle(tmp_path / "bundle"), "lsfg-vk-2.0.0")
    result = service.lsfg_game(APPID, {"multiplier": 2})

    def outdated():
        return service.lsfg_status()["outdated_launch"]

    # No receipt: Panel never wrote this game's launch options, so there is nothing of its own to rewrite.
    assert outdated() == {}
    config = service.lsfg.config_path
    path = {"name": "LSFGVK_CONFIG", "before": None, "applied": result["env"]["LSFGVK_CONFIG"]}
    config.write_text(config.read_text().replace("allow_fp16 = true", "allow_fp16 = false"))
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE, path, WSI_OFF))
    assert outdated() == {APPID: result["env"]}
    assert "allow_fp16 = false" in config.read_text()
    # Cut between the note of what it was about to write and Steam's answer.
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE, path, WSI, pending=True))
    assert outdated() == {APPID: result["env"]}
    # Written before Panel knew that Proton may turn the layer off.
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE, path, WSI))
    assert outdated() == {APPID: result["env"]}
    service.set_launch_receipt(APPID, "lsfg", _receipt(*(
        {"name": name, "before": None, "applied": value} for name, value in result["env"].items())))
    assert outdated() == {}
    off = service.lsfg_game(APPID, {**result["profile"], "hdr": False})
    # Steam never took the change: the game still shows its HDR.
    assert outdated() == {APPID: off["env"]}
    service.set_launch_receipt(APPID, "lsfg", _receipt(PROFILE, path, WSI_OFF, HDR))
    assert outdated() == {}
    service.lsfg_game(APPID, None)
    assert outdated() == {APPID: {}}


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
