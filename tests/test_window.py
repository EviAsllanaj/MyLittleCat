from pathlib import Path
import time
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest
from PyQt5.QtCore import QPoint, QRect, Qt
from PyQt5.QtWidgets import QMessageBox

from dajuzhi.assets import AnimationLibrary
from dajuzhi.state_machine import PetStateMachine
from dajuzhi import window as window_module
from dajuzhi.window import DesktopPetWindow


ASSET_ROOT = Path(__file__).parents[1] / "assets" / "frames"


class FakeStartupRegistration:
    def __init__(self, *, enabled=False, supported=True, fail_on=None):
        self.enabled = enabled
        self.is_supported = supported
        self.fail_on = fail_on
        self.calls = []

    def is_enabled(self):
        self.calls.append("is_enabled")
        return self.enabled

    def enable(self):
        self.calls.append("enable")
        if self.fail_on == "enable":
            raise OSError("registry unavailable")
        self.enabled = True

    def disable(self):
        self.calls.append("disable")
        if self.fail_on == "disable":
            raise OSError("registry unavailable")
        self.enabled = False


def make_window(qtbot, startup_registration=None):
    library = AnimationLibrary(ASSET_ROOT)
    kwargs = {"geometry_provider": lambda: QRect(0, 0, 1920, 1040)}
    if startup_registration is not None:
        kwargs["startup_registration"] = startup_registration
    window = DesktopPetWindow(library, PetStateMachine(), **kwargs)
    qtbot.addWidget(window)
    return window


def test_window_has_transparent_always_on_top_tool_flags(qtbot):
    window = make_window(qtbot)
    flags = window.windowFlags()

    assert window.size().width() == 200
    assert window.size().height() == 200
    assert flags & Qt.FramelessWindowHint
    assert flags & Qt.WindowStaysOnTopHint
    assert flags & Qt.Tool
    assert window.testAttribute(Qt.WA_TranslucentBackground)


def test_initial_position_is_bottom_center_of_available_geometry():
    assert DesktopPetWindow.initial_position(QRect(0, 0, 1920, 1040)) == QPoint(860, 840)


def test_state_change_resets_frame_and_uses_state_interval(qtbot):
    window = make_window(qtbot)
    window.frame_index = 3

    window.change_state("sleep")

    assert window.frame_index == 0
    assert window.animation_timer.interval() == 300
    assert window.machine.state == "sleep"


def test_drop_lands_on_available_desktop_and_returns_to_idle(qtbot):
    window = make_window(qtbot)
    window.move(100, 100)
    window.change_state("drag")

    window.begin_drop()
    for _ in range(100):
        window.tick_motion()
        if not window.drop.active:
            break

    assert window.y() == 840
    assert window.machine.state == "idle_stand"


def test_sleep_schedules_wake_up_and_transitions_to_stretch(qtbot):
    window = make_window(qtbot)

    window.change_state("sleep")

    assert window.state_timer.isActive()
    assert 10_000 <= window.state_timer.interval() <= 25_000
    window.wake_from_sleep()
    assert window.machine.state == "stretch"


def test_idle_sit_cannot_leave_before_twenty_seconds(qtbot):
    window = make_window(qtbot)
    window.change_state("idle_sit")
    window.state_started_at = time.monotonic()

    window.make_decision()

    assert window.machine.state == "idle_sit"


def test_curious_animation_that_selects_walk_gets_cursor_target(qtbot):
    window = make_window(qtbot)
    window.change_state("curious")
    window.frame_index = 3
    window.machine.rng.choices = lambda *args, **kwargs: ["walk"]

    window.advance_frame()

    assert window.machine.state == "walk"
    assert window.target_x is not None


def test_nearby_cursor_deterministically_gets_attention_after_one_second(qtbot):
    window = make_window(qtbot)
    center = window.frameGeometry().center()
    nearby = QPoint(center.x() + 100, center.y())

    window.observe_cursor(nearby, now=10.0)
    assert window.machine.state == "idle_stand"

    window.observe_cursor(nearby, now=10.5)
    assert window.machine.state == "curious"
    assert window.facing == 1


def test_leaving_attention_range_resets_cursor_dwell(qtbot):
    window = make_window(qtbot)
    center = window.frameGeometry().center()
    nearby = QPoint(center.x() - 100, center.y())
    far_away = QPoint(center.x() + 800, center.y())

    window.observe_cursor(nearby, now=10.0)
    window.observe_cursor(far_away, now=10.5)
    window.observe_cursor(nearby, now=11.0)

    assert window.machine.state == "idle_stand"


def test_cursor_attention_has_a_cooldown_after_reacting(qtbot):
    window = make_window(qtbot)
    center = window.frameGeometry().center()
    nearby = QPoint(center.x() + 100, center.y())

    window.observe_cursor(nearby, now=10.0)
    window.observe_cursor(nearby, now=10.5)
    assert window.machine.state == "curious"

    window.change_state("idle_stand")
    window.observe_cursor(nearby, now=11.0)
    window.observe_cursor(nearby, now=11.5)
    assert window.machine.state == "idle_stand"

    window.observe_cursor(nearby, now=23.0)
    window.observe_cursor(nearby, now=23.5)
    assert window.machine.state == "curious"


def test_incompatible_state_transition_resets_cursor_dwell(qtbot):
    window = make_window(qtbot)
    center = window.frameGeometry().center()
    nearby = QPoint(center.x() + 100, center.y())

    window.observe_cursor(nearby, now=10.0)
    window.change_state("drag")
    window.change_state("idle_stand")
    window.observe_cursor(nearby, now=10.5)

    assert window.machine.state == "idle_stand"


def test_transparent_window_uses_sprite_alpha_as_hit_region(qtbot):
    window = make_window(qtbot)

    assert not window.mask().isEmpty()
    assert window.mask().contains(QPoint(0, 0)) is False


def test_pounce_moves_toward_captured_cursor_target(qtbot):
    window = make_window(qtbot)
    window.move(100, window.ground_y())
    window.change_state("pounce")
    window.target_x = 400

    window.tick_motion()

    assert window.x() > 100


def test_distant_walk_target_uses_run_state(qtbot):
    window = make_window(qtbot)
    window.move(0, window.ground_y())
    window.machine.rng.choices = lambda *args, **kwargs: ["walk"]
    window.machine.rng.randint = lambda low, high: high

    window.make_decision()

    assert window.machine.state == "run"
    assert window.target_x == 1720


def test_motion_bounds_refresh_when_pet_moves_to_another_screen(qtbot):
    geometry = [QRect(0, 0, 1920, 1040)]
    library = AnimationLibrary(ASSET_ROOT)
    window = DesktopPetWindow(
        library,
        PetStateMachine(),
        geometry_provider=lambda: geometry[0],
    )
    qtbot.addWidget(window)
    window.change_state("walk")
    window.target_x = -1000
    geometry[0] = QRect(-1280, 0, 1280, 984)

    window.tick_motion()

    assert window.movement.min_x == -1280
    assert window.movement.max_x == -200


def test_walk_speed_is_about_sixty_pixels_per_second(qtbot):
    window = make_window(qtbot)
    window.move(100, window.ground_y())
    window.change_state("walk")
    window.target_x = 500

    for _ in range(100):
        window.tick_motion()

    assert 195 <= window.x() <= 197


def test_autonomous_decision_interval_is_between_two_and_five_seconds(qtbot):
    window = make_window(qtbot)
    window.machine.rng.randint = lambda low, high: low

    window.schedule_decision()

    assert window.decision_timer.interval() == 2_000


def test_run_stops_running_after_reaching_destination(qtbot):
    window = make_window(qtbot)
    window.move(100, window.ground_y())
    window.change_state("run")
    window.target_x = 100.5

    window.tick_motion()

    assert window.machine.state in {"idle_stand", "idle_sit"}
    assert window.target_x is None


def test_drag_uses_screen_under_cursor_to_cross_monitors(qtbot):
    primary = QRect(0, 0, 1920, 1040)
    secondary = QRect(-1280, 0, 1280, 984)
    library = AnimationLibrary(ASSET_ROOT)
    window = DesktopPetWindow(
        library,
        PetStateMachine(),
        geometry_provider=lambda: primary,
        drag_geometry_provider=lambda point: secondary if point.x() < 0 else primary,
    )
    qtbot.addWidget(window)

    assert window.drag_geometry(QPoint(-500, 200)) == secondary
    assert window.drag_geometry(QPoint(500, 200)) == primary


def test_unshown_window_uses_cursor_as_initial_screen_anchor(qtbot):
    window = make_window(qtbot)
    cursor = QPoint(-500, 200)

    assert window.screen_anchor(cursor) == cursor


def test_context_menu_keeps_existing_controls_and_reflects_startup_state(qtbot):
    registration = FakeStartupRegistration(enabled=True)
    window = make_window(qtbot, registration)

    menu, actions = window.build_context_menu()

    assert menu.parent() is window
    assert actions.pause.text() == "Pause"
    assert actions.reset.text() == "Reset position"
    assert actions.startup.text() == "Start with Windows"
    assert actions.startup.isCheckable()
    assert actions.startup.isChecked()
    assert actions.startup.isVisible()
    assert actions.exit.text() == "Exit MyLittleCat"
    assert registration.calls == ["is_enabled"]
    with pytest.raises(FrozenInstanceError):
        actions.pause = actions.exit

    window.toggle_pause()
    _menu, paused_actions = window.build_context_menu()
    assert paused_actions.pause.text() == "Resume"


@pytest.mark.parametrize("registration", [None, FakeStartupRegistration(supported=False)])
def test_context_menu_hides_startup_when_registration_is_unavailable(
    qtbot, registration
):
    window = make_window(qtbot, registration)

    _menu, actions = window.build_context_menu()

    assert not actions.startup.isVisible()
    if registration is not None:
        assert registration.calls == []


def test_set_startup_enabled_calls_registration_and_rebuild_reflects_state(qtbot):
    registration = FakeStartupRegistration()
    window = make_window(qtbot, registration)

    window.set_startup_enabled(True)
    _menu, enabled_actions = window.build_context_menu()
    window.set_startup_enabled(False)
    _menu, disabled_actions = window.build_context_menu()

    assert registration.calls.count("enable") == 1
    assert registration.calls.count("disable") == 1
    assert enabled_actions.startup.isChecked()
    assert not disabled_actions.startup.isChecked()


@pytest.mark.parametrize("enabled", [1, "yes", None])
def test_set_startup_enabled_rejects_non_bool_values(qtbot, enabled):
    registration = FakeStartupRegistration()
    window = make_window(qtbot, registration)

    with pytest.raises(TypeError, match="enabled must be a bool"):
        window.set_startup_enabled(enabled)

    assert registration.calls == []


@pytest.mark.parametrize("registration", [None, FakeStartupRegistration(supported=False)])
def test_set_startup_enabled_rejects_unsupported_registration(qtbot, registration):
    window = make_window(qtbot, registration)

    with pytest.raises(RuntimeError, match="startup registration is not supported"):
        window.set_startup_enabled(True)

    if registration is not None:
        assert registration.calls == []


def test_startup_failure_keeps_prior_state_and_warns_without_blocking(
    qtbot, monkeypatch
):
    registration = FakeStartupRegistration(enabled=True, fail_on="disable")
    window = make_window(qtbot, registration)
    warnings = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda parent, title, message: warnings.append((parent, title, message)),
    )

    window.set_startup_enabled(False)
    _menu, actions = window.build_context_menu()

    assert registration.enabled is True
    assert actions.startup.isChecked()
    assert registration.calls.count("disable") == 1
    assert warnings == [
        (window, "MyLittleCat", "Could not update the startup setting.")
    ]


@pytest.mark.parametrize("selected_name", ["pause", "reset", "startup", "exit"])
def test_context_menu_event_routes_each_selected_action_once(
    qtbot, monkeypatch, selected_name
):
    registration = FakeStartupRegistration()
    window = make_window(qtbot, registration)
    menu, actions = window.build_context_menu()
    selected = getattr(actions, selected_name)
    if selected_name == "startup":
        selected.setChecked(True)

    exec_calls = []

    class SelectingMenu:
        def exec_(self, position):
            exec_calls.append(position)
            return selected

    calls = []
    monkeypatch.setattr(
        window, "build_context_menu", lambda: (SelectingMenu(), actions)
    )
    monkeypatch.setattr(window, "toggle_pause", lambda: calls.append("pause"))
    monkeypatch.setattr(window, "reset_position", lambda: calls.append("reset"))
    monkeypatch.setattr(
        window,
        "set_startup_enabled",
        lambda enabled: calls.append(("startup", enabled)),
    )

    class FakeApplication:
        @staticmethod
        def quit():
            calls.append("exit")

    monkeypatch.setattr(window_module, "QApplication", FakeApplication)
    event = SimpleNamespace(globalPos=lambda: QPoint(11, 22))

    window.contextMenuEvent(event)

    expected = ("startup", True) if selected_name == "startup" else selected_name
    assert calls == [expected]
    assert exec_calls == [QPoint(11, 22)]
    menu.deleteLater()
