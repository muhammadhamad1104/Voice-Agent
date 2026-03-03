"""Neon circular overlay indicator (PySide6).

A small, always-on-top, translucent circle that shows the agent state:
  • Idle       → dim cyan glow, gentle pulse
  • Listening  → bright cyan, expanding ring
  • Thinking   → rotating gradient
  • Speaking   → pulsing magenta
  • Error      → red flash
  • Confirming → amber blink

The window is frameless, click-through, and stays in the bottom-right corner.
"""

from __future__ import annotations

import math
import sys
from enum import Enum, auto

from PySide6.QtCore import (
    QPointF,
    QRectF,
    Qt,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QPainter,
    QPaintEvent,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QWidget


class AgentUIState(Enum):
    IDLE = auto()
    LISTENING = auto()
    THINKING = auto()
    SPEAKING = auto()
    ERROR = auto()
    CONFIRMING = auto()


# Colour palette
_COLOURS: dict[AgentUIState, tuple[QColor, QColor]] = {
    AgentUIState.IDLE:       (QColor(0, 255, 255, 80),  QColor(0, 255, 255, 180)),
    AgentUIState.LISTENING:  (QColor(0, 255, 255, 150), QColor(0, 255, 255, 255)),
    AgentUIState.THINKING:   (QColor(100, 200, 255, 150), QColor(200, 100, 255, 200)),
    AgentUIState.SPEAKING:   (QColor(255, 0, 200, 120), QColor(255, 0, 200, 220)),
    AgentUIState.ERROR:      (QColor(255, 40, 40, 150), QColor(255, 40, 40, 255)),
    AgentUIState.CONFIRMING: (QColor(255, 180, 0, 120), QColor(255, 180, 0, 220)),
}


class NeonOverlay(QWidget):
    """Frameless, translucent, always-on-top neon circle indicator."""

    state_changed = Signal(AgentUIState)

    SIZE = 80
    _angle: float = 0.0
    _pulse: float = 0.0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state = AgentUIState.IDLE
        self._tick = 0

        # Window flags: tool window, stay on top, frameless, transparent
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.SIZE, self.SIZE)

        # Position in bottom-right
        self._reposition()

        # Animation timer (60 fps)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start(16)

    # ── Public API ───────────────────────────────────────────────────────

    @property
    def agent_state(self) -> AgentUIState:
        return self._state

    @Slot(AgentUIState)
    def set_state(self, state: AgentUIState) -> None:
        self._state = state
        self.state_changed.emit(state)
        self.update()

    # ── Internal ─────────────────────────────────────────────────────────

    def _reposition(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geom = screen.availableGeometry()
        x = geom.right() - self.SIZE - 30
        y = geom.bottom() - self.SIZE - 30
        self.move(x, y)

    @Slot()
    def _on_tick(self) -> None:
        self._tick += 1
        self._angle = (self._angle + 3) % 360
        self._pulse = (math.sin(self._tick * 0.08) + 1) / 2  # 0..1
        self.update()

    # ── Painting ─────────────────────────────────────────────────────────

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        centre = QPointF(self.SIZE / 2, self.SIZE / 2)
        radius = self.SIZE / 2 - 4

        inner_col, outer_col = _COLOURS.get(
            self._state, _COLOURS[AgentUIState.IDLE]
        )

        # Pulsing alpha modulation
        alpha_mod = 0.6 + 0.4 * self._pulse
        inner = QColor(inner_col)
        inner.setAlphaF(min(1.0, inner.alphaF() * alpha_mod))
        outer = QColor(outer_col)
        outer.setAlphaF(min(1.0, outer.alphaF() * alpha_mod))

        if self._state == AgentUIState.THINKING:
            # Rotating conical gradient
            grad = QConicalGradient(centre, self._angle)
            grad.setColorAt(0.0, inner)
            grad.setColorAt(0.5, outer)
            grad.setColorAt(1.0, inner)
            painter.setBrush(QBrush(grad))
        else:
            # Radial glow
            grad = QRadialGradient(centre, radius)
            grad.setColorAt(0.0, outer)
            grad.setColorAt(0.7, inner)
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setBrush(QBrush(grad))

        # Outer ring
        pen_col = QColor(outer)
        pen_col.setAlphaF(min(1.0, 0.5 + 0.5 * self._pulse))
        painter.setPen(QPen(pen_col, 2.0))

        rect = QRectF(4, 4, self.SIZE - 8, self.SIZE - 8)
        painter.drawEllipse(rect)

        painter.end()


# ── Convenience launcher ─────────────────────────────────────────────────────


def run_overlay_standalone() -> None:
    """Launch the overlay as a standalone window (for testing)."""
    app = QApplication.instance() or QApplication(sys.argv)
    overlay = NeonOverlay()
    overlay.show()
    app.exec()
