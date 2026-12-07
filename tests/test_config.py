import json

import pytest

from winwhisper.config import (
    DEFAULT_HOTKEYS,
    Settings,
    app_data_dir,
    legacy_app_data_dir,
    load_settings,
    load_settings_report,
    save_settings,
)
from winwhisper.hotkey_actions import default_hotkeys
from winwhisper.hotkey_settings import normalize_hotkey_profile


def test_defaults_when_no_file_exists(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))

    settings = load_settings()

    assert settings == Settings()
    assert settings.paste_mode == "auto"
    assert settings.check_for_updates is True
    assert settings.append_trailing_space is True
    assert settings.newline_commands is False
    assert settings.last_update_check_at is None
    assert settings.audio_input_device is None
    assert settings.audio_input_device_name is None
    assert settings.audio_input_device_host_api is None
    assert settings.language_favorites == ["en", "es", None]
    assert settings.custom_vocabulary == []
    assert (tmp_path / "settings.json").exists()


def test_new_profiles_ship_without_quick_language_shortcuts():
    # Ctrl+Shift+E and Ctrl+Shift+S belong to editors, browsers, and Word.
    assert DEFAULT_HOTKEYS["force_english"] == ""
    assert DEFAULT_HOTKEYS["force_spanish"] == ""
    assert DEFAULT_HOTKEYS["force_language_3"] == ""


def test_toggle_default_avoids_the_macos_input_source_switcher():
    assert default_hotkeys("win32")["toggle_recording"] == "<ctrl>+<alt>+<space>"
    assert default_hotkeys("linux")["toggle_recording"] == "<ctrl>+<alt>+<space>"
    assert default_hotkeys("darwin")["toggle_recording"] == "<ctrl>+<shift>+<space>"


def test_saved_hotkeys_survive_a_default_change(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    saved = {
        "toggle_recording": "<ctrl>+<alt>+<space>",
        "force_english": "<ctrl>+<shift>+e",
        "force_spanish": "<ctrl>+<shift>+s",
    }
    (tmp_path / "settings.json").write_text(
        json.dumps({"hotkeys": saved}), encoding="utf-8"
    )

    settings = load_settings()

    assert settings.hotkeys == saved
    assert normalize_hotkey_profile(settings.hotkeys, platform="win32") == saved


def test_settings_accept_every_catalog_language_and_normalize_picker_labels():
    assert Settings(language_mode="French (fr)").language_mode == "fr"
    assert Settings(language_mode="yue").language_mode == "yue"

    with pytest.raises(ValueError, match="Unsupported language mode"):
        Settings(language_mode="not-a-language")


def test_settings_normalize_three_quick_language_favorites():
    settings = Settings(language_favorites=["French (fr)", "Japanese", "Not pinned"])

    assert settings.language_favorites == ["fr", "ja", None]

    with pytest.raises(ValueError, match="only once"):
        Settings(language_favorites=["fr", "French"])


def test_settings_normalize_audio_input_device_and_recover_invalid_saved_value(
    monkeypatch, tmp_path
):
    assert Settings(audio_input_device="4").audio_input_device == 4
    assert Settings(audio_input_device="System Default").audio_input_device is None
    assert Settings(audio_input_device_name="  PodMic  ").audio_input_device_name == "PodMic"
    assert Settings(audio_input_device_name="").audio_input_device_name is None
    assert (
        Settings(audio_input_device_host_api="  MME  ").audio_input_device_host_api
        == "MME"
    )
    assert Settings(audio_input_device_host_api=" ").audio_input_device_host_api is None

    with pytest.raises(ValueError, match="Audio input device"):
        Settings(audio_input_device=-1)

    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text(
        json.dumps({"audio_input_device": "missing", "model_size": "medium"}),
        encoding="utf-8",
    )

    settings = load_settings()

    assert settings.audio_input_device is None
    assert settings.model_size == "medium"


def test_settings_accept_gpu_as_an_alias_for_cuda():
    assert Settings(device="gpu").device == "cuda"
    assert Settings(device="GPU").device == "cuda"
    assert Settings(device="auto").device == "auto"
    assert Settings().device == "cpu"

    with pytest.raises(ValueError, match="Unsupported device"):
        Settings(device="mps")

    assert Settings(compute_type="FLOAT16").compute_type == "float16"
    with pytest.raises(ValueError, match="Unsupported compute type"):
        Settings(compute_type="float8")


def test_saved_gpu_device_is_normalized_on_load(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text(
        json.dumps({"device": "gpu", "compute_type": "float16"}),
        encoding="utf-8",
    )

    settings = load_settings()

    assert settings.device == "cuda"
    assert settings.compute_type == "float16"


def test_legacy_voice_activation_settings_preserve_gpu_and_mouse(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    hotkeys = {"force_english": "<mouse_x1>", "force_spanish": "<mouse_x2>"}
    (tmp_path / "settings.json").write_text(
        json.dumps({
            "wake_word_enabled": True,
            "wake_phrases": ["hey speech"],
            "device": "cuda",
            "compute_type": "float16",
            "hotkeys": hotkeys,
        }),
        encoding="utf-8",
    )
    settings = load_settings()
    assert settings.device == "cuda"
    assert settings.compute_type == "float16"
    for action, combo in hotkeys.items():
        assert settings.hotkeys[action] == combo
    assert "wake_word_enabled" not in settings.model_dump()


def test_unusable_saved_device_falls_back_to_cpu_without_losing_other_settings(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text(
        json.dumps({"device": "mps", "compute_type": "float8", "model_size": "medium"}),
        encoding="utf-8",
    )

    settings = load_settings()

    assert settings.device == "cpu"
    assert settings.compute_type == "int8"
    assert settings.model_size == "medium"


def test_invalid_saved_language_falls_back_to_auto_without_losing_other_settings(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text(
        json.dumps({"language_mode": "not-a-language", "model_size": "medium"}),
        encoding="utf-8",
    )

    settings = load_settings()

    assert settings.language_mode == "auto"
    assert settings.model_size == "medium"


def test_old_hotkey_settings_keep_english_and_spanish_as_favorites(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    hotkeys = {
        "toggle_recording": "<ctrl>+<alt>+<space>",
        "force_english": "<ctrl>+<shift>+e",
        "force_spanish": "<ctrl>+<shift>+s",
    }
    (tmp_path / "settings.json").write_text(
        json.dumps({"hotkeys": hotkeys}),
        encoding="utf-8",
    )

    settings = load_settings()

    assert settings.language_favorites == ["en", "es", None]
    assert settings.hotkeys == hotkeys


def test_custom_vocabulary_round_trips_through_settings_file(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    save_settings(Settings(custom_vocabulary=["README", "Claude Code"]))

    settings = load_settings()

    assert settings.custom_vocabulary == ["README", "Claude Code"]


def test_default_app_data_dir_uses_speech_name(monkeypatch, tmp_path):
    import sys

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("WINWHISPER_APPDATA_DIR", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))

    assert app_data_dir() == tmp_path / "Speech"
    assert legacy_app_data_dir() == tmp_path / "WinWhisperDictate"


def test_default_app_data_dir_on_macos(monkeypatch):
    import sys
    from pathlib import Path

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.delenv("WINWHISPER_APPDATA_DIR", raising=False)

    assert app_data_dir() == Path.home() / "Library" / "Application Support" / "Speech"


def test_default_app_data_dir_on_linux_respects_xdg(monkeypatch, tmp_path):
    import sys
    from pathlib import Path

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("WINWHISPER_APPDATA_DIR", raising=False)

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert app_data_dir() == tmp_path / "speech"

    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert app_data_dir() == Path.home() / ".config" / "speech"


def test_legacy_settings_are_migrated_to_speech_appdata(monkeypatch, tmp_path):
    import sys

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("WINWHISPER_APPDATA_DIR", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    legacy_dir = tmp_path / "WinWhisperDictate"
    legacy_dir.mkdir()
    (legacy_dir / "settings.json").write_text(
        json.dumps({"model_size": "medium"}),
        encoding="utf-8",
    )

    settings = load_settings()

    assert settings.model_size == "medium"
    assert (tmp_path / "Speech" / "settings.json").exists()


def test_save_load_round_trip(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    settings = Settings(
        model_size="medium",
        device="cuda",
        compute_type="float16",
        language_mode="en",
        cleanup_mode="none",
        paste_mode="clipboard_ctrl_v",
        delete_audio_after_transcription=False,
        check_for_updates=False,
        last_update_check_at=1_780_000_000.0,
        hotkeys={**DEFAULT_HOTKEYS, "toggle_recording": "<ctrl>+<shift>+space"},
    )

    save_settings(settings)

    assert load_settings() == settings


def test_ctrl_shift_v_paste_mode_is_valid(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    settings = Settings(paste_mode="clipboard_ctrl_shift_v")

    save_settings(settings)

    assert load_settings().paste_mode == "clipboard_ctrl_shift_v"


def test_unknown_keys_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text(
        json.dumps({"model_size": "medium", "unknown": "ignored"}),
        encoding="utf-8",
    )

    settings = load_settings()

    assert settings.model_size == "medium"
    assert not hasattr(settings, "unknown")


def test_corrupt_json_falls_back_to_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text("{not json", encoding="utf-8")

    assert load_settings() == Settings()
    assert not (tmp_path / "settings.json").exists()
    assert (tmp_path / "settings.json.corrupt").exists()


def test_load_settings_report_first_run_when_file_absent(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))

    report = load_settings_report()

    assert report.first_run is True
    assert report.notices == []
    assert report.settings == Settings()
    assert (tmp_path / "settings.json").exists()


def test_load_settings_report_first_run_false_when_file_exists(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    save_settings(Settings(model_size="medium"))

    report = load_settings_report()

    assert report.first_run is False
    assert report.notices == []
    assert report.settings.model_size == "medium"


def test_load_settings_report_drops_only_bad_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    hotkeys = {"toggle_recording": "ctrl+alt+x"}
    (tmp_path / "settings.json").write_text(
        json.dumps(
            {
                "custom_vocabulary": 5,
                "hotkeys": hotkeys,
                "audio_input_device": 3,
                "audio_input_device_name": "USB Mic",
                "model_size": "medium",
            }
        ),
        encoding="utf-8",
    )

    report = load_settings_report()

    assert report.first_run is False
    assert report.settings.custom_vocabulary == []
    assert report.settings.hotkeys == hotkeys
    assert report.settings.audio_input_device == 3
    assert report.settings.audio_input_device_name == "USB Mic"
    assert report.settings.model_size == "medium"
    assert report.notices == [
        "Settings key(s) ignored: custom_vocabulary (restored defaults for them)"
    ]
    assert not (tmp_path / "settings.json.corrupt").exists()
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert "custom_vocabulary" in saved
    assert saved["custom_vocabulary"] == []
    assert saved["hotkeys"] == hotkeys


def test_load_settings_report_unparsable_json_quarantines(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text("{not json", encoding="utf-8")

    report = load_settings_report()

    assert report.first_run is False
    assert report.settings == Settings()
    assert report.notices == [
        "Settings could not be read; previous copy saved as settings.json.corrupt"
    ]
    assert not (tmp_path / "settings.json").exists()
    assert (tmp_path / "settings.json.corrupt").exists()


def test_save_settings_is_atomic(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    settings = Settings(model_size="medium")

    save_settings(settings)

    assert (tmp_path / "settings.json").exists()
    assert not (tmp_path / "settings.json.tmp").exists()
    assert load_settings().model_size == "medium"


def test_model_size_is_lenient():
    assert Settings(model_size="  ").model_size == "small"
    assert Settings(model_size="").model_size == "small"
    assert Settings(model_size="large-v3-turbo").model_size == "large-v3-turbo"
    assert Settings(model_size="custom-distil").model_size == "custom-distil"


def test_unknown_model_size_is_kept_on_load(monkeypatch, tmp_path):
    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text(
        json.dumps({"model_size": "distil-large-v3"}),
        encoding="utf-8",
    )

    settings = load_settings()

    assert settings.model_size == "distil-large-v3"


def test_migrate_type_error_quarantines_settings(monkeypatch, tmp_path):
    import winwhisper.config as config_module

    monkeypatch.setenv("WINWHISPER_APPDATA_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text(
        json.dumps({"model_size": "small"}),
        encoding="utf-8",
    )

    def boom(data):
        raise TypeError("migration exploded")

    monkeypatch.setattr(config_module, "_migrate_device", boom)

    report = load_settings_report()

    assert report.notices == [
        "Settings could not be read; previous copy saved as settings.json.corrupt"
    ]
    assert (tmp_path / "settings.json.corrupt").exists()
