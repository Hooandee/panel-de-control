from upscalers import diagnostics, logread

# 007 First Light (reports PDC-HU92 and PDC-YQVT): one query floods the log after startup.
STARTUP = (
    "[12:00:00.001] [I] OptiScaler v10.0.0-dev loaded\n"
    "[12:00:01.204] [I] FSR4FeatureDx12::Init Creating new FSR 4.1.2 upscaler 1280x720 -> 1280x800\n"
)
FLOOD = "[12:00:{:02d}.{:03d}] [I] NvParameter::Get queried, returning custom 0x1B7D110, real: 0x{:X}\n"


def test_flooded_log_keeps_startup_lines_in_the_excerpt(tmp_path):
    flood = "".join(FLOOD.format(i // 1000 % 60, i % 1000, 0x2F000 + i) for i in range(5000))
    (tmp_path / logread.LOG_NAME).write_text(STARTUP + flood)

    excerpt = diagnostics._log_excerpt(tmp_path)

    assert any("Creating new FSR 4.1.2 upscaler" in line for line in excerpt)
    assert sum("queried, returning custom" in line for line in excerpt) == 1
    assert excerpt[-1].endswith("(x5000)")


def test_lines_that_differ_apart_from_numbers_stay_separate_when_not_consecutive(tmp_path):
    (tmp_path / logread.LOG_NAME).write_text(
        "[I] Creating new FSR upscaler 1280x720\n[W] swapchain recreated\n[I] Creating new FSR upscaler 1920x1080\n")

    assert [line.split("] ", 1)[1] for line in diagnostics._log_excerpt(tmp_path)] == [
        "Creating new FSR upscaler 1280x720", "swapchain recreated", "Creating new FSR upscaler 1920x1080"]


def test_huge_log_keeps_startup_lines_from_the_head(tmp_path, monkeypatch):
    # 007 First Light on a Steam Machine: a 1.6 GB log whose last megabytes are all the same query.
    monkeypatch.setattr(logread, "HEAD_BYTES", 4096)
    monkeypatch.setattr(logread, "MAX_BYTES", 16384)
    flood = "".join(FLOOD.format(i // 1000 % 60, i % 1000, 0x2F000 + i) for i in range(2000))
    (tmp_path / logread.LOG_NAME).write_text(STARTUP + flood)

    excerpt = diagnostics._log_excerpt(tmp_path)

    assert "Creating new FSR 4.1.2 upscaler" in excerpt[0]
    assert excerpt[-1].endswith(")") and "queried, returning custom" in excerpt[-1]
    assert not any(line.startswith(("2]", "]")) for line in excerpt)


def test_consecutive_lines_with_different_values_stay_separate(tmp_path):
    (tmp_path / logread.LOG_NAME).write_text(
        "[12:00:01.001] [I] Creating new FSR upscaler 1280x720\n[12:00:02.002] [I] Creating new FSR upscaler 1920x1080\n"
        "[12:00:03.003] [E] custom init failed HRESULT 0x887A0005\n[12:00:04.004] [E] custom init failed HRESULT 0x887A0006\n")

    assert len(diagnostics._log_excerpt(tmp_path)) == 4
