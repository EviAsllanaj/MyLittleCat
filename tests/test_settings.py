from dajuzhi.settings import PetSettings, SettingsStore


def test_settings_round_trip(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    expected = PetSettings(mood=84, x=120, y=340)

    store.save(expected)

    assert store.load() == expected


def test_corrupt_settings_fall_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("not-json", encoding="utf-8")

    assert SettingsStore(path).load() == PetSettings()


def test_invalid_values_are_clamped_or_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"mood": 999, "x": "left", "y": 20}', encoding="utf-8")

    assert SettingsStore(path).load() == PetSettings(mood=100, x=None, y=20)
