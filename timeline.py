from PySide6.QtCore import Qt, QRectF, QSize, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .models import parse_timestamp


class TimelineWidget(QWidget):
    subtitleClicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.subtitles = []
        self.selected_row = -1
        self.setMinimumHeight(150)
        self.setMouseTracking(True)

    def sizeHint(self):
        return QSize(900, max(150, 52 + len(self.subtitles) * 27))

    def set_data(self, subtitles, selected_row=-1):
        self.subtitles = list(subtitles)
        self.selected_row = selected_row
        self.setMinimumHeight(max(150, 52 + len(self.subtitles) * 27))
        self.updateGeometry()
        self.update()

    def set_selected_row(self, row):
        self.selected_row = row
        self.update()

    def _tick_step(self, total_ms):
        seconds = max(1, total_ms / 1000)
        choices = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600]
        target = seconds / 8
        return next((step * 1000 for step in choices if step >= target), 7200 * 1000)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#0c1524"))

        left = 76
        right = 18
        axis_y = 28
        usable_width = max(1, self.width() - left - right)

        valid = []
        for index, subtitle in enumerate(self.subtitles):
            start = parse_timestamp(subtitle.start)
            end = parse_timestamp(subtitle.end)
            if start is not None and end is not None and end > start:
                valid.append((index, start, end))

        if valid:
            min_time = min(item[1] for item in valid)
            max_time = max(item[2] for item in valid)
        else:
            min_time = 0
            max_time = 60000

        if max_time <= min_time:
            max_time = min_time + 1000

        total = max_time - min_time
        step = self._tick_step(total)

        painter.setPen(QPen(QColor("#27364c"), 1))
        painter.drawLine(left, axis_y, self.width() - right, axis_y)

        first_tick = (min_time // step) * step
        tick = first_tick
        while tick <= max_time + step:
            x = left + ((tick - min_time) / total) * usable_width
            painter.setPen(QPen(QColor("#26364d"), 1))
            painter.drawLine(int(x), axis_y + 3, int(x), self.height() - 8)
            painter.setPen(QColor("#8ea3bd"))
            label_seconds = max(0, tick // 1000)
            hours, remainder = divmod(label_seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            label = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
            painter.setFont(QFont("Inter", 8))
            painter.drawText(QRectF(x - 35, 3, 70, 20), Qt.AlignmentFlag.AlignHCenter, label)
            tick += step

        valid_by_index = {index: (start, end) for index, start, end in valid}

        for index, subtitle in enumerate(self.subtitles):
            y = 40 + index * 27
            painter.setFont(QFont("Inter", 8))
            painter.setPen(QColor("#7f93ad"))
            painter.drawText(QRectF(8, y, 58, 20), Qt.AlignmentFlag.AlignVCenter, f"{index + 1:03d}")

            painter.setPen(QPen(QColor("#1d2a3d"), 1))
            painter.drawLine(left, y + 20, self.width() - right, y + 20)

            if index not in valid_by_index:
                painter.setPen(QColor("#f27c86"))
                painter.drawText(QRectF(left + 5, y + 1, 180, 18), Qt.AlignmentFlag.AlignVCenter, "Invalid timing")
                continue

            start, end = valid_by_index[index]
            x1 = left + ((start - min_time) / total) * usable_width
            x2 = left + ((end - min_time) / total) * usable_width
            width = max(5, x2 - x1)
            selected = index == self.selected_row

            fill = QColor("#4c8dff" if selected else "#28537f")
            border = QColor("#8bb7ff" if selected else "#3e709f")
            painter.setBrush(fill)
            painter.setPen(QPen(border, 1))
            block = QRectF(x1, y + 3, width, 16)
            painter.drawRoundedRect(block, 4, 4)

            if width > 42:
                painter.setPen(QColor("#f4f8ff"))
                painter.setFont(QFont("Inter", 7))
                label = subtitle.text.replace("\n", " ")
                painter.drawText(QRectF(x1 + 5, y + 2, width - 10, 18), Qt.AlignmentFlag.AlignVCenter, label)

        painter.end()

    def mousePressEvent(self, event):
        y = event.position().y()
        if y >= 40:
            row = int((y - 40) // 27)
            if 0 <= row < len(self.subtitles):
                self.subtitleClicked.emit(row)
        super().mousePressEvent(event)
