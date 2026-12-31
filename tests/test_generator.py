import copy
import math
import re
from pathlib import Path

import pytest
from PIL import Image

from generator import SpecError, generate, glyph, menu_layout, parse, render
from generator.generate import yq

GOLDEN = Path(__file__).parent / "golden"


def test_kitchen_matches_golden(kitchen):
    files = render(parse(kitchen))
    for rel, golden in [
        ("kitchen-dial.yaml", "kitchen-dial.yaml"),
        ("dial_builder/kitchen-dial/navigation.yaml", "navigation.yaml"),
        ("dial_builder/kitchen-dial/frames.yaml", "frames.yaml"),
    ]:
        assert files[rel] == (GOLDEN / golden).read_text(), rel


def test_four_icons_match_hand_tuned_layout():
    assert menu_layout(4) == ([(-143, -46), (-61, -137), (61, -137), (143, -46)], 72, 28)


def test_watcher_input_and_screen_scale(kitchen):
    files = render(parse(kitchen))
    input_yaml = files["dial_builder/core/input.yaml"]
    board_yaml = files["dial_builder/core/board.yaml"]
    navigation_yaml = files["dial_builder/kitchen-dial/navigation.yaml"]
    toggle_yaml = files["dial_builder/apps/toggle.yaml"]
    light_yaml = files["dial_builder/apps/light.yaml"]
    media_yaml = files["dial_builder/apps/media.yaml"]
    assert "platform: spd2010" in input_yaml
    assert "number: 15" in board_yaml
    assert "pin: GPIO3" in board_yaml
    assert "multiply: 4.1" in board_yaml
    assert "id: battery_icon_0" in navigation_yaml
    assert "id: battery_pct_0" in navigation_yaml
    assert r"\U000F0079" in navigation_yaml
    assert "update_interval: 50ms" in input_yaml
    assert "id: open_app, idx: !lambda 'return id(menu_sel);'" in input_yaml
    assert "touch_threshold" not in input_yaml
    assert "Rotary turns do not toggle switches" in toggle_yaml
    assert "width: 348" in light_yaml
    assert "width: 354" in media_yaml
    assert "adjustable: true" in light_yaml and "on_change:" in light_yaml
    assert "adjustable: true" in media_yaml and "on_change:" in media_yaml
    assert "change_rate: 2880" in light_yaml and "change_rate: 2880" in media_yaml
    assert "touch_arc_drag" in input_yaml and "script.execute: idle_timer" in input_yaml
    assert "id: boot_page" in navigation_yaml and 'text: "PUSC PRZYCISK"' in navigation_yaml
    assert "delay: 15s" in navigation_yaml and "&& id(app) != 2" in navigation_yaml
    for timer in ("screen_off_after", "light_sleep_after", "deep_sleep_after", "power_off_after"):
        assert f"id: {timer}" in navigation_yaml
        assert "restore_value: true" in navigation_yaml


def test_menu_pages_keep_six_large_icons_per_page_and_swipe_three_pages():
    apps = [
        {"key": chr(ord("a") + i), "type": "light", "entity": f"light.lamp_{i}", "label": f"Lamp {i}"}
        for i in range(18)
    ]
    files = render(parse({"name": "eighteen", "apps": apps}))
    navigation = files["dial_builder/eighteen/navigation.yaml"]
    assert "id: menu_page_0" in navigation
    assert "id: menu_page_1" in navigation
    assert "id: menu_page_2" in navigation
    assert "idx: 6" in navigation
    assert "idx: 12" in navigation
    assert "id: menu_page_swipe" in navigation
    assert "return id(swipe_dx) < 0;" in files["dial_builder/core/input.yaml"]
    assert menu_layout(6)[1] == 72


@pytest.mark.parametrize("count", range(1, 7))
def test_icons_never_overlap(count):
    points, size, _ = menu_layout(count)
    for (x1, y1), (x2, y2) in zip(points, points[1:], strict=False):
        assert math.dist((x1, y1), (x2, y2)) >= size
    assert all(y <= 0 for _, y in points)


def test_glyph():
    assert glyph("mdi:thermometer") == "\U000f050f"
    assert glyph("lamp") == "\U000f06b5"


def test_yq_escapes():
    assert yq('a"b\\c') == '"a\\"b\\\\c"'
    assert yq("\U000f050f") == '"\\U000F050F"'
    assert yq("café") == '"caf\\u00E9"'


def _app(**kw):
    return {"key": "a", "type": "light", "entity": "light.a", **kw}


@pytest.mark.parametrize(
    "change, message",
    [
        ({"name": "Kitchen Dial"}, "name"),
        ({"apps": []}, "1 to 18"),
        ({"apps": [_app(key=k) for k in "abcdefghijklmnopqrs"]}, "1 to 18"),
        ({"apps": [_app(), _app()]}, "unique"),
        ({"apps": [_app(key="menu")]}, "reserved"),
        ({"apps": [_app(key="Bad")]}, "key"),
        ({"apps": [_app(type="vacuum")]}, "type"),
        ({"apps": [_app(entity="switch.a")]}, "light entity"),
        ({"apps": [_app(colour="red")]}, "colour"),
        ({"apps": [_app(icon="mdi:not-an-icon")]}, "Unknown icon"),
        ({"apps": [{"key": "m", "type": "media", "entity": "media_player.m"}]}, "ha_url"),
        ({"apps": [_app()], "voice": {"satellite": "media_player.x"}}, "satellite"),
        ({"apps": [_app()], "secrets": {"api_key": "bad key"}}, "Secret"),
        ({"apps": [_app()], "voice": {"satellite": "assist_satellite.x", "frames": 33}}, "between 2 and 32"),
    ],
)
def test_invalid_specs(change, message):
    spec = {"name": "dial", "apps": [_app()], **change}
    with pytest.raises(SpecError, match=message):
        parse(spec)


def test_defaults():
    spec = parse({"name": "dial", "apps": [_app(colour="#e8a41c")]})
    app = spec.apps[0]
    assert (app.label, app.colour, app.icon) == ("A", "0xE8A41C", "mdi:lightbulb")


def test_builtin_voice_generates_watcher_audio_and_wake_words(tmp_path):
    spec = parse({"name": "dial", "apps": [_app()], "voice": {"mode": "built_in"}})
    files = render(spec)
    device = files["dial.yaml"]
    assert "file: dial_builder/apps/watcher_voice.yaml" in device
    voice = files["dial_builder/apps/watcher_voice.yaml"]
    for expected in (
        "platform: es8311",
        "platform: es7243e",
        "address: 0x14",
        "mic_gain: 24dB",
        "i2s_mclk_pin: GPIO10",
        "i2s_bclk_pin: GPIO11",
        "i2s_lrclk_pin: GPIO12",
        "full_duplex: true",
        "i2s_din_pin: GPIO15",
        "channel: right",
        "i2s_dout_pin: GPIO16",
        "model: okay_nabu",
        "model: alexa",
        "probability_cutoff: 0.93",
        "vad: {}",
        "gain_factor: 4",
        "task_core: 1",
        "ring_buffer_duration: 500ms",
        "voice_assistant.start",
        "micro_wake_word: watcher_wake_word",
        "speaker: watcher_assist_input",
        "use_wake_word: true",
        "wake_word_audio: {}",
        "on_stt_vad_start:",
        "on_wake_word_rejected:",
        "speaker.volume_set:",
        "volume_initial: 100%",
        "volume_max: 100%",
        "announcement_volume: 100%",
        "volume: 100%",
        "watcher_assist_had_speech",
        "watcher_mww_ready",
        "timeout: 15s",
        "on_tts_stream_end:",
        "internal: false",
        "announcement_pipeline:",
        "media_pipeline:",
        "timeout: 90s",
        "  on_wake_word_detected:",
        "    - voice_assistant.start:",
    ):
        assert expected in voice
    core = files["dial_builder/core/board.yaml"]
    assert "number: 12" in core and "watcher_usb_power_present" in core
    nav = files["dial_builder/dial/navigation.yaml"]
    assert "esp_light_sleep_start()" in nav
    assert "id: watcher_deep_sleep" in nav
    assert "micro_wake_word.start:" in nav
    assert "speaker.stop:" in nav and "id: watcher_speaker" in nav
    assert 'format: "Entering ESP32 light sleep"' in nav
    assert 'ESP_LOGI("dial_power", "Light sleep returned, result=%d"' in nav
    assert "id: watcher_audio_mixer" not in nav
    assert spec.friendly_name == "Dial"
    assert spec.art_size == 240


def test_screen_ui_leaves_battery_timers_in_home_assistant():
    panel = (Path(__file__).parents[1] / "frontend" / "src" / "dial-builder-panel.ts").read_text()
    assert 'choose("Turn screen off after"' not in panel
    assert 'choose("Enter light sleep after"' not in panel
    assert 'choose("Enter deep sleep after"' not in panel
    assert 'choose("Power off after"' not in panel
    assert "configured from the Dial's device page in" in panel


def test_names_in_capitals_can_be_turned_off():
    assert parse({"name": "dial", "apps": [_app(label="Kitchen")]}).apps[0].label == "KITCHEN"
    assert (
        parse({"name": "dial", "names_in_capitals": False, "apps": [_app(label="Kitchen")]}).apps[0].label == "Kitchen"
    )


def test_generate_is_idempotent(kitchen):
    assert generate(kitchen).changed
    assert generate(kitchen).changed == []


def test_custom_file_is_never_overwritten(kitchen, tmp_path):
    custom = tmp_path / "dial_builder" / "kitchen-dial" / "custom.yaml"
    generate(kitchen)
    custom.write_text("logger:\n  level: DEBUG\n")
    generate(kitchen)
    assert custom.read_text() == "logger:\n  level: DEBUG\n"
    custom.unlink()
    generate(kitchen)
    assert custom.exists()


def test_legacy_custom_file_is_moved(kitchen, tmp_path):
    legacy = tmp_path / "kitchen-dial-custom.yaml"
    legacy.write_text("logger:\n  level: DEBUG\n")
    generate(kitchen)
    assert not legacy.exists()
    assert (tmp_path / "dial_builder" / "kitchen-dial" / "custom.yaml").read_text() == "logger:\n  level: DEBUG\n"
    assert not list(tmp_path.glob("*-custom.yaml"))


def test_refuses_foreign_device_file(kitchen, tmp_path):
    (tmp_path / "kitchen-dial.yaml").write_text("esphome:\n  name: mine\n")
    with pytest.raises(SpecError, match="not made by Dial Builder"):
        generate(kitchen)
    generate(kitchen, force=True)


def test_app_change_only_touches_generated_files(kitchen, tmp_path):
    generate(kitchen)
    changed = copy.deepcopy(kitchen)
    changed["apps"][0]["colour"] = "0x123456"
    paths = {p.relative_to(tmp_path).as_posix() for p in generate(changed).changed}
    assert paths == {"dial_builder/kitchen-dial/navigation.yaml", "kitchen-dial.yaml"}


def _gif(path, frames=10, colour=(255, 0, 0)):
    imgs = [Image.new("RGB", (64, 64), colour) for _ in range(frames)]
    imgs[0].save(path, save_all=True, append_images=imgs[1:])
    return str(path)


def test_gif_upload_and_reset(kitchen, tmp_path):
    frames = tmp_path / "dial_builder" / "kitchen-dial" / "frames"
    kitchen["voice"]["gif"] = _gif(tmp_path / "upload.gif")
    generate(kitchen)
    assert len(list(frames.glob("voice_*.png"))) == 24
    assert Image.open(frames / "voice_00.png").getpixel((80, 80)) == (255, 0, 0)

    del kitchen["voice"]["gif"]
    assert generate(kitchen).changed == []

    kitchen["voice"]["gif"] = "default"
    generate(kitchen)
    assert not (tmp_path / "dial_builder" / "kitchen-dial" / "animation.gif").exists()
    assert Image.open(frames / "voice_00.png").getpixel((80, 80)) != (255, 0, 0)


def test_no_voice_means_no_frames(kitchen, tmp_path):
    del kitchen["voice"]
    generate(kitchen)
    assert not (tmp_path / "dial_builder" / "kitchen-dial" / "frames").exists()
    assert "apps/voice.yaml" not in (tmp_path / "kitchen-dial.yaml").read_text()


@pytest.mark.parametrize("spec_file", ["controls.yaml", "readouts.yaml"])
def test_every_type_renders(spec_file, tmp_path):
    import yaml

    raw = yaml.safe_load((Path(__file__).parent / "specs" / spec_file).read_text())
    raw["esphome_dir"] = str(tmp_path)
    files = render(parse(raw))
    device = files[f"{raw['name']}.yaml"]
    for app in raw["apps"]:
        assert f"  {app['key']}: !include" in device


def test_domains_map_to_one_type():
    from generator import APP_TYPES, DOMAIN_TYPES

    assert sum(len(m["domains"]) for m in APP_TYPES.values()) == len(DOMAIN_TYPES)
    assert DOMAIN_TYPES["input_boolean"] == "toggle"
    assert DOMAIN_TYPES["scene"] == "action"


def test_template_vars():
    def app(**kw):
        return parse({"name": "d", "apps": [kw]}).apps[0]

    assert app(key="b", type="action", entity="button.ring").template_vars == {"run_action": "button.press"}
    assert app(key="n", type="number", entity="input_number.v").template_vars["set_action"] == "input_number.set_value"
    sel = app(key="s", type="select", entity="select.mode", options=["A", "B"])
    assert sel.template_vars == {"select_action": "select.select_option", "options": ["A", "B"]}
    assert app(key="l", type="lock", entity="lock.door").holds


def test_hold_routes_only_to_locks(tmp_path):
    raw = {
        "name": "d",
        "esphome_dir": str(tmp_path),
        "apps": [
            {"key": "a", "type": "toggle", "entity": "switch.a"},
            {"key": "door", "type": "lock", "entity": "lock.door"},
        ],
    }
    nav = render(parse(raw))["dial_builder/d/navigation.yaml"]
    assert "case 2: id(door_hold).execute(); break;" in nav
    assert "a_hold" not in nav


def _initial_values(nav: str) -> dict[str, int]:
    block = nav.split("\nnumber:\n")[1].split("\nbutton:\n")[0]
    return {k: int(v) for k, v in re.findall(r"id: (\w+)\n(?:    .*\n)*?    initial_value: (\d+)", block)}


def test_screen_settings_become_entities(kitchen):
    kitchen.pop("screen")
    nav = render(parse(kitchen))["dial_builder/kitchen-dial/navigation.yaml"]
    assert _initial_values(nav) == {
        "screen_brightness": 100,
        "idle_brightness": 0,
        "dim_after": 0,
        "screen_off_after": 0,
        "light_sleep_after": 0,
        "deep_sleep_after": 0,
        "power_off_after": 0,
    }
    assert "name: Wake screen" in nav
    assert "id: now_playing_after" not in nav
    assert "      - delay: 15s" in nav and "- script.execute: go_home" in nav
    kitchen["screen"] = {"brightness": 60, "idle_after": 30, "now_playing_after": 0}
    kitchen["apps"] = [a for a in kitchen["apps"] if a["type"] != "media"]
    nav = render(parse(kitchen))["dial_builder/kitchen-dial/navigation.yaml"]
    assert _initial_values(nav) == {
        "screen_brightness": 60,
        "idle_brightness": 0,
        "dim_after": 30,
        "screen_off_after": 0,
        "light_sleep_after": 0,
        "deep_sleep_after": 0,
        "power_off_after": 0,
    }


def test_screen_limits(kitchen):
    for bad in (
        {"brightness": 5},
        {"idle_after": -1},
        {"brightness": 50, "idle_brightness": 60},
        {"now_playing_after": -5},
        {"deep_sleep_after": 900, "light_sleep_after": 1800},
        {"power_off_after": 30, "screen_off_after": 60},
        {"power_off_after": 86405},
    ):
        kitchen["screen"] = bad
        with pytest.raises(SpecError):
            parse(kitchen)


def test_on_off_fan_uses_toggle_screen(kitchen):
    kitchen["apps"] = [{"key": "dry", "type": "fan", "entity": "fan.dehumidifier", "on_off": True}]
    device = render(parse(kitchen))["kitchen-dial.yaml"]
    assert "dial_builder/apps/toggle.yaml" in device and "set_action" not in device
