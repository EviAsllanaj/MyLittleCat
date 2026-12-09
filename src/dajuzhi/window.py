from __future__ import annotations

import time
import random
import ctypes
import sys
from ctypes import wintypes
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol

from PyQt5.QtCore import QPoint, QRect, Qt, QTimer
from PyQt5.QtGui import QCloseEvent, QCursor, QMouseEvent, QRegion
from PyQt5.QtWidgets import (
    QAction,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QCheckBox,
    QComboBox,
    QApplication,
    QLabel,
    QMenu,
    QMessageBox,
    QWidget,
)

from .assets import AnimationLibrary
from .config import (
    ANIMATIONS,
    AUTONOMY_DECISION_MAX_MS,
    AUTONOMY_DECISION_MIN_MS,
    CURSOR_CHECK_MS,
    DRAG_THRESHOLD_PX,
    MOTION_TICK_MS,
    PETTING_DURATION_S,
    PETTING_MAX_SPEED_PX_S,
    RUN_SPEED_PX_S,
    WALK_SPEED_PX_S,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from .interactions import DragTracker, PettingTracker, cursor_distance
from .physics import DropPhysics, MovementController
from .state_machine import PetStateMachine
from .settings import PetSettings


def system_idle_seconds() -> float:
    if sys.platform != "win32":
        return 0.0
    class LastInput(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    info = LastInput()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xffffffff) / 1000.0


class _StartupRegistration(Protocol):
    is_supported: bool

    def is_enabled(self) -> bool: ...

    def enable(self) -> None: ...

    def disable(self) -> None: ...


@dataclass(frozen=True)
class ContextActions:
    pause: QAction
    reset: QAction
    startup: QAction
    exit: QAction


class DesktopPetWindow(QWidget):
    def __init__(
        self,
        library: AnimationLibrary,
        machine: PetStateMachine,
        geometry_provider: Callable[[], QRect] | None = None,
        drag_geometry_provider: Callable[[QPoint], QRect] | None = None,
        startup_registration: _StartupRegistration | None = None,
        preferences: PetSettings | None = None,
    ) -> None:
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool,
        )
        self.preferences = preferences or PetSettings()
        self.library = library
        self.machine = machine
        self._geometry_provider = geometry_provider or self._current_screen_geometry
        self._drag_geometry_provider = drag_geometry_provider
        self._startup_registration = startup_registration
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.setMouseTracking(True)

        self.sprite = QLabel(self)
        self.sprite.setGeometry(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
        self.sprite.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        self.sprite.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.frame_index = 0
        self.completed_loops = 0
        self.facing = 1
        self.target_x: float | None = None
        self.target_y: float | None = None
        self.motion_y = float(self.y())
        self.smart_sleep_phase = None
        self.follow_cursor = False
        self.paused = False
        self.drag_offset = QPoint()
        self.drag_tracker = DragTracker(DRAG_THRESHOLD_PX)
        self.petting_tracker = PettingTracker(
            PETTING_DURATION_S, PETTING_MAX_SPEED_PX_S
        )
        self._cursor_near_since: float | None = None
        self._cursor_cooldown_until = 0.0

        geometry = self._geometry_provider()
        self.move(self.initial_position(geometry))
        self.motion_x = float(self.x())
        self.movement = MovementController(
            geometry.left(), geometry.left() + geometry.width() - self.width()
        )
        self.drop = DropPhysics(self.ground_y())

        self.animation_timer = QTimer(self)
        self.animation_timer.timeout.connect(self.advance_frame)
        self.motion_timer = QTimer(self)
        self.motion_timer.timeout.connect(self.tick_motion)
        self.cursor_timer = QTimer(self)
        self.cursor_timer.timeout.connect(self.check_cursor)
        self.decision_timer = QTimer(self)
        self.decision_timer.setSingleShot(True)
        self.decision_timer.timeout.connect(self.make_decision)
        self.mood_timer = QTimer(self)
        self.mood_timer.timeout.connect(lambda: self.machine.decay_mood(3))
        self.state_timer = QTimer(self)
        self.state_timer.setSingleShot(True)
        self.state_timer.timeout.connect(self.wake_from_sleep)

        self._sync_machine_state()
        self.animation_timer.start()
        self.motion_timer.start(MOTION_TICK_MS)
        self.cursor_timer.start(CURSOR_CHECK_MS)
        self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(self.check_system_idle)
        self.idle_timer.start(500)
        self.mood_timer.start(5 * 60 * 1000)
        self.schedule_decision()

    @staticmethod
    def initial_position(geometry: QRect) -> QPoint:
        x = geometry.left() + (geometry.width() - WINDOW_WIDTH) // 2
        y = geometry.top() + geometry.height() - WINDOW_HEIGHT
        return QPoint(x, y)

    def _current_screen_geometry(self) -> QRect:
        cursor = QCursor.pos()
        screen = QApplication.screenAt(self.screen_anchor(cursor))
        screen = screen or QApplication.screenAt(cursor) or QApplication.primaryScreen()
        if screen is None:
            return QRect(0, 0, 1920, 1080)
        return screen.availableGeometry()

    def screen_anchor(self, cursor_position: QPoint | None = None) -> QPoint:
        cursor = cursor_position or QCursor.pos()
        return self.frameGeometry().center() if self.isVisible() else cursor

    def ground_y(self) -> int:
        geometry = self._geometry_provider()
        return geometry.top() + geometry.height() - self.height()

    def drag_geometry(self, cursor_position: QPoint) -> QRect:
        if self._drag_geometry_provider is not None:
            return self._drag_geometry_provider(cursor_position)
        screen = QApplication.screenAt(cursor_position)
        return screen.availableGeometry() if screen else self._geometry_provider()

    def _sync_machine_state(self) -> None:
        self.state_timer.stop()
        self.state_started_at = time.monotonic()
        self.frame_index = 0
        self.completed_loops = 0
        self.next_blink_at = time.monotonic() + random.uniform(3.0, 8.0)
        if self.machine.state not in {"idle_stand", "idle_sit"}:
            self._cursor_near_since = None
        if self.machine.state not in {"walk", "run", "pounce"}:
            self.target_x = None
            self.target_y = None
        spec = ANIMATIONS[self.machine.state]
        self.animation_timer.setInterval(max(20, round(spec.frame_interval_ms * 100 / self.preferences.animation_speed)))
        if self.machine.state == "sleep" and self.smart_sleep_phase != "sleep":
            self.state_timer.start(self.machine.rng.randint(10_000, 25_000))
        self.render_frame()

    def change_state(self, state: str) -> None:
        if self.machine.state != state:
            self.machine.transition(state)
        self._sync_machine_state()

    def render_frame(self) -> None:
        # Keep resting poses stable; briefly show the existing eyelid frames.
        index = self.frame_index
        if self.machine.state == "sleep":
            index = 0
        elif self.machine.state in {"idle_stand", "idle_sit"}:
            elapsed = time.monotonic() - self.next_blink_at
            if elapsed >= 0.3:
                self.next_blink_at = time.monotonic() + random.uniform(3.0, 8.0)
                index = 0
            elif elapsed >= 0:
                index = 3 if 0.1 <= elapsed < 0.2 else 2
            else:
                index = 0
        pixmap = self.library.frame(self.machine.state, index, self.facing)
        size = round(pixmap.width() * self.preferences.size / 100)
        pixmap = pixmap.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.sprite.setPixmap(pixmap)
        x = (self.width() - pixmap.width()) // 2
        y = self.height() - pixmap.height()
        self.setMask(QRegion(pixmap.mask()).translated(x, y))

    def advance_frame(self) -> None:
        if self.paused:
            return
        spec = ANIMATIONS[self.machine.state]
        next_index = self.frame_index + 1
        if next_index < spec.frame_count:
            self.frame_index = next_index
        else:
            self.completed_loops += 1
            if spec.loop and (spec.max_loops is None or self.completed_loops < spec.max_loops):
                self.frame_index = 0
            else:
                if self.smart_sleep_phase == "stretch" and self.machine.state == "stretch":
                    self.smart_sleep_phase = "sleep"
                    self.change_state("sleep")
                    return
                previous = self.machine.state
                self.machine.animation_finished()
                if self.machine.state != previous:
                    if previous == "curious" and self.machine.state in {"walk", "pounce"}:
                        self.target_x = self._cursor_target_x()
                        geometry = self._geometry_provider()
                        self.target_y = min(geometry.bottom() - self.height() + 1, max(geometry.top(), QCursor.pos().y() - self.height() // 2)) if self.preferences.roaming == "entire_screen" else float(self.y())
                    self._sync_machine_state()
                    return
                self.frame_index = 0
        self.render_frame()

    def schedule_decision(self) -> None:
        self.decision_timer.start(
            round(self.machine.rng.randint(
                AUTONOMY_DECISION_MIN_MS, AUTONOMY_DECISION_MAX_MS
            ) * 100 / self.preferences.activity)
        )

    def make_decision(self) -> None:
        if not self.smart_sleep_phase and not self.follow_cursor and not self.paused and not self.drop.active and self.machine.state in {
            "idle_stand",
            "idle_sit",
        }:
            if self.machine.state == "idle_sit":
                sitting_for = time.monotonic() - self.state_started_at
                if sitting_for < 2:
                    self.schedule_decision()
                    return
                if sitting_for < 5:
                    if self.machine.rng.random() < 0.6:
                        self.change_state("idle_stand")
                    self.schedule_decision()
                    return

            previous = self.machine.state
            self.machine.decide()
            if self.machine.state == "sleep" and not self.preferences.naps:
                self.machine.transition("idle_stand")
            if self.machine.state in {"walk", "run"}:
                geometry = self._geometry_provider()
                self.target_x = self.machine.rng.randint(
                    geometry.left(), geometry.left() + geometry.width() - self.width()
                )
                self.target_y = self.choose_roaming_y(geometry)
                if self.preferences.roaming == "edges":
                    if self.machine.rng.choice((True, False)):
                        self.target_x = self.machine.rng.choice((geometry.left(), geometry.left() + geometry.width() - self.width()))
                        self.target_y = self.machine.rng.randint(geometry.top(), max(geometry.top(), self.ground_y()))
                if (
                    self.machine.state == "walk"
                    and abs(self.target_x - self.x()) > geometry.width() * 0.5
                ):
                    self.machine.transition("run")
            if self.machine.state != previous:
                self._sync_machine_state()
        self.schedule_decision()

    def choose_roaming_y(self, geometry: QRect) -> float:
        top = geometry.top()
        bottom = max(top, geometry.top() + geometry.height() - self.height())
        if self.preferences.roaming == "entire_screen":
            return float(self.machine.rng.randint(top, bottom))
        if self.preferences.roaming == "edges":
            return float(self.machine.rng.choice((top, bottom)))
        return float(bottom)

    def _cursor_target_x(self) -> int:
        geometry = self._geometry_provider()
        minimum = geometry.left()
        maximum = geometry.left() + geometry.width() - self.width()
        desired = QCursor.pos().x() - self.width() // 2
        return min(maximum, max(minimum, desired))

    def wake_from_sleep(self) -> None:
        if self.machine.state == "sleep":
            self.change_state("stretch")

    def tick_motion(self) -> None:
        if self.paused:
            return
        geometry = self._geometry_provider()
        self.movement = MovementController(
            geometry.left(), geometry.left() + geometry.width() - self.width()
        )
        if self.drop.active:
            self.drop.ground_y = geometry.top() + geometry.height() - self.height()
            y, landed = self.drop.step()
            self.move(self.x(), round(y))
            if landed:
                self.machine.drag_released()
                self._sync_machine_state()
            return

        if self.machine.state not in {"walk", "run", "pounce"} or self.target_x is None:
            return
        if abs(self.motion_x - self.x()) > 1.0:
            self.motion_x = float(self.x())
        speed_px_s = WALK_SPEED_PX_S if self.machine.state == "walk" else RUN_SPEED_PX_S
        if self.machine.state == "pounce":
            speed_px_s *= 1.5
        step_distance = speed_px_s * self.preferences.speed / 100 * MOTION_TICK_MS / 1000.0
        if abs(self.motion_y - self.y()) > 1.0:
            self.motion_y = float(self.y())
        import math
        tx = min(self.movement.max_x, max(self.movement.min_x, self.target_x))
        ty = self.target_y if self.target_y is not None else float(self.y())
        if self.preferences.roaming == "taskbar":
            ty = float(self.ground_y())
        ty = min(self.ground_y(), max(geometry.top(), ty))
        dx, dy = tx - self.motion_x, ty - self.motion_y
        distance = math.hypot(dx, dy)
        arrived = distance <= step_distance
        fraction = 1.0 if arrived else step_distance / distance
        if abs(dx) > 0.1:
            self.facing = 1 if dx > 0 else -1
        self.motion_x += dx * fraction
        self.motion_y += dy * fraction
        self.move(round(self.motion_x), round(self.motion_y))
        self.render_frame()
        if arrived:
            self.target_x = None
            self.target_y = None
            if self.machine.state == "pounce":
                return
            self.machine.destination_reached()
            self._sync_machine_state()

    def begin_drop(self) -> None:
        self.drop.ground_y = self.ground_y()
        self.drop.start(self.y())
        if not self.drop.active:
            self.move(self.x(), self.ground_y())
            self.machine.drag_released()
            self._sync_machine_state()

    def observe_cursor(self, cursor: QPoint, now: float | None = None) -> None:
        if not self.preferences.chase or self.paused or self.machine.state not in {"idle_stand", "idle_sit"}:
            self._cursor_near_since = None
            return
        observed_at = time.monotonic() if now is None else now
        center = self.frameGeometry().center()
        distance = cursor_distance(
            (cursor.x(), cursor.y()), (center.x(), center.y())
        )
        if not 25 <= distance <= 360 or observed_at < self._cursor_cooldown_until:
            self._cursor_near_since = None
            return
        if self._cursor_near_since is None:
            self._cursor_near_since = observed_at
            return
        if observed_at - self._cursor_near_since < 0.5:
            return
        self._cursor_near_since = None
        self._cursor_cooldown_until = observed_at + 12.0
        self.facing = 1 if cursor.x() >= center.x() else -1
        self.change_state("curious")

    def check_system_idle(self) -> None:
        if self.paused or self.drop.active or self.machine.state == "drag":
            return
        inactive = self.preferences.smart_sleep and self.preferences.naps and system_idle_seconds() >= self.preferences.idle_seconds
        if inactive and not self.smart_sleep_phase:
            self.smart_sleep_phase = "stretch"
            self.change_state("stretch")
        elif not inactive and self.smart_sleep_phase:
            self.smart_sleep_phase = None
            self.change_state("stretch")

    def check_cursor(self) -> None:
        if self.smart_sleep_phase:
            return
        if not self.follow_cursor:
            self.observe_cursor(QCursor.pos())
            return
        if self.paused or self.drop.active or self.machine.state in {"drag", "pet_happy"}:
            return
        cursor = QCursor.pos()
        geometry = self._geometry_provider()
        x = max(geometry.left(), min(geometry.right() - self.width() + 1,
                cursor.x() - self.width() // 2 + 45))
        y = max(geometry.top(), min(self.ground_y(), cursor.y() - self.height() // 2 + 45))
        if self.preferences.roaming == "taskbar":
            y = self.ground_y()
        if self.preferences.roaming == "edges":
            candidates = [(x, geometry.top()), (x, self.ground_y()),
                          (geometry.left(), y), (geometry.right() - self.width() + 1, y)]
            x, y = min(candidates, key=lambda p: (p[0]-x)**2 + (p[1]-y)**2)
        distance = ((x-self.x())**2 + (y-self.y())**2)**0.5
        if distance < 18:
            if self.machine.state in {"walk", "run", "pounce"}:
                self.change_state("idle_stand")
            return
        state = "run" if distance > 220 else "walk"
        if self.machine.state != state:
            self.change_state(state)
        self.target_x, self.target_y = x, y

    def toggle_follow_cursor(self, enabled: bool) -> None:
        self.follow_cursor = enabled
        if not enabled:
            self.change_state("idle_stand")
        else:
            self.check_cursor()


    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            self.drag_tracker.press((event.globalX(), event.globalY()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.LeftButton:
            if self.drag_tracker.move((event.globalX(), event.globalY())):
                if self.machine.state != "drag":
                    self.machine.drag_started()
                    self._sync_machine_state()
                next_position = event.globalPos() - self.drag_offset
                geometry = self.drag_geometry(event.globalPos())
                x = min(
                    geometry.left() + geometry.width() - self.width(),
                    max(geometry.left(), next_position.x()),
                )
                y = min(
                    geometry.top() + geometry.height() - self.height(),
                    max(geometry.top(), next_position.y()),
                )
                self.move(x, y)
                self.motion_x = float(x)
            event.accept()
            return

        local = event.pos()
        if self.petting_tracker.move(time.monotonic(), (local.x(), local.y())):
            if self.machine.state != "pet_happy":
                self.machine.pet_started()
                self._sync_machine_state()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            was_dragging = self.drag_tracker.release()
            if was_dragging:
                self.begin_drop()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def enterEvent(self, event) -> None:
        local = self.mapFromGlobal(QCursor.pos())
        self.petting_tracker.enter(time.monotonic(), (local.x(), local.y()))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.petting_tracker.leave()
        if self.machine.state == "pet_happy":
            QTimer.singleShot(500, self._finish_petting)
        super().leaveEvent(event)

    def _finish_petting(self) -> None:
        if self.machine.state == "pet_happy" and not self.underMouse():
            self.machine.pet_ended()
            self._sync_machine_state()

    def reset_position(self) -> None:
        self.move(self.initial_position(self._geometry_provider()))
        self.motion_x = float(self.x())
        self.machine.transition("idle_stand")
        self._sync_machine_state()

    def toggle_pause(self) -> None:
        self.paused = not self.paused

    def build_context_menu(self) -> tuple[QMenu, ContextActions]:
        menu = QMenu(self)
        pause = menu.addAction("Resume" if self.paused else "Pause")
        reset = menu.addAction("Reset position")
        startup = menu.addAction("Start with Windows")
        startup.setCheckable(True)
        registration = self._startup_registration
        startup_supported = registration is not None and registration.is_supported
        startup.setVisible(startup_supported)
        if startup_supported:
            startup.setChecked(registration.is_enabled())
        follow = menu.addAction("Follow cursor")
        follow.setCheckable(True)
        follow.setChecked(self.follow_cursor)
        follow.toggled.connect(self.toggle_follow_cursor)
        menu.addAction("Settings...", self.open_settings)
        menu.addSeparator()
        exit_action = menu.addAction("Exit MyLittleCat")
        return menu, ContextActions(pause, reset, startup, exit_action)

    def open_settings(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("MyLittleCat Settings")
        layout = QFormLayout(dialog)
        controls = {}
        for key, label, low, high in (
            ("activity", "Activity frequency", 25, 200),
            ("speed", "Movement speed", 25, 200),
            ("animation_speed", "Animation speed", 50, 200),
            ("size", "Cat size", 50, 150),
        ):
            control = QSpinBox(dialog)
            control.setRange(low, high)
            control.setSuffix("%")
            control.setValue(getattr(self.preferences, key))
            layout.addRow(label, control)
            controls[key] = control
        roaming = QComboBox(dialog)
        for label, value in (("Taskbar only", "taskbar"), ("Screen edges", "edges"), ("Entire screen", "entire_screen")):
            roaming.addItem(label, value)
        roaming.setCurrentIndex(roaming.findData(self.preferences.roaming))
        layout.addRow("Roaming area", roaming)
        chase = QCheckBox(dialog)
        chase.setChecked(self.preferences.chase)
        layout.addRow("React to cursor", chase)
        naps = QCheckBox(dialog)
        naps.setChecked(self.preferences.naps)
        layout.addRow("Allow naps", naps)
        smart_sleep = QCheckBox(dialog)
        smart_sleep.setChecked(self.preferences.smart_sleep)
        layout.addRow("Sleep when computer is idle", smart_sleep)
        idle_seconds = QSpinBox(dialog)
        idle_seconds.setRange(10, 600)
        idle_seconds.setSuffix(" sec")
        idle_seconds.setValue(self.preferences.idle_seconds)
        layout.addRow("Sleep after inactivity", idle_seconds)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec_() == QDialog.Accepted:
            self.preferences = replace(self.preferences,
                **{key: control.value() for key, control in controls.items()},
                chase=chase.isChecked(), naps=naps.isChecked(), roaming=roaming.currentData(), smart_sleep=smart_sleep.isChecked(), idle_seconds=idle_seconds.value())
            self.smart_sleep_phase = None
            self.reset_position()
            if not self.preferences.naps and self.machine.state == "sleep":
                self.change_state("idle_stand")
            self.animation_timer.setInterval(max(20, round(
                ANIMATIONS[self.machine.state].frame_interval_ms * 100 /
                self.preferences.animation_speed)))
            self.render_frame()
            self.schedule_decision()

    def set_startup_enabled(self, enabled: bool) -> None:
        if type(enabled) is not bool:
            raise TypeError("enabled must be a bool")
        registration = self._startup_registration
        if registration is None or not registration.is_supported:
            raise RuntimeError("startup registration is not supported")
        try:
            if enabled:
                registration.enable()
            else:
                registration.disable()
        except Exception:
            QMessageBox.warning(
                self,
                "MyLittleCat",
                "Could not update the startup setting.",
            )

    def contextMenuEvent(self, event) -> None:
        menu, actions = self.build_context_menu()
        selected = menu.exec_(event.globalPos())
        if selected == actions.pause:
            self.toggle_pause()
        elif selected == actions.reset:
            self.reset_position()
        elif selected == actions.startup:
            self.set_startup_enabled(actions.startup.isChecked())
        elif selected == actions.exit:
            QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        for timer in (
            self.animation_timer,
            self.motion_timer,
            self.cursor_timer,
            self.decision_timer,
            self.mood_timer,
            self.idle_timer,
            self.state_timer,
        ):
            timer.stop()
        super().closeEvent(event)
