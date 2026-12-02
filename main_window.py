from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QColor, QFont, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QLineEdit,
    QStatusBar,
)

from .formats import parse_file_content, serialize_file_content
from .models import Subtitle, format_timestamp, parse_duration, parse_timestamp
from .timeline import TimelineWidget
from .validation import validate_subtitles


class SnapshotCommand(QUndoCommand):
    def __init__(self, window, before, after, label, selected_row=-1):
        super().__init__(label)
        self.window = window
        self.before = deepcopy(before)
        self.after = deepcopy(after)
        self.selected_row = selected_row

    def undo(self):
        self.window.apply_snapshot(self.before)

    def redo(self):
        self.window.apply_snapshot(self.after, self.selected_row)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.subtitles = []
        self.file_path = None
        self.file_format = "srt"
        self._loading = False
        self._last_snapshot = []
        self.undo_stack = QUndoStack(self)

        self.setWindowTitle("Subtitle Studio")
        self.resize(1480, 920)
        self.setMinimumSize(1050, 680)
        self.setAcceptDrops(True)

        self._build_ui()
        self._build_actions()
        self.undo_stack.cleanChanged.connect(self._update_window_title)
        self.apply_snapshot([])
        self.undo_stack.setClean()
        self._update_window_title()

    def _build_ui(self):
        self.setStyleSheet(self._stylesheet())

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(12)

        header = QHBoxLayout()
        brand_stack = QVBoxLayout()
        brand_stack.setSpacing(1)

        brand = QLabel("SUBTITLE STUDIO")
        brand.setObjectName("brand")
        subtitle = QLabel("Precision editing workspace")
        subtitle.setObjectName("mutedText")
        brand_stack.addWidget(brand)
        brand_stack.addWidget(subtitle)
        header.addLayout(brand_stack)
        header.addStretch(1)

        self.file_label = QLabel("No file open")
        self.file_label.setObjectName("fileLabel")
        header.addWidget(self.file_label)

        self.open_button = self._button("Open file", "primaryButton")
        self.save_button = self._button("Save", "secondaryButton")
        self.export_button = self._button("Export", "secondaryButton")
        self.open_button.clicked.connect(self.open_file)
        self.save_button.clicked.connect(self.save_file)
        self.export_button.clicked.connect(self.export_dialog)
        header.addWidget(self.open_button)
        header.addWidget(self.save_button)
        header.addWidget(self.export_button)
        root.addLayout(header)

        command_bar = QHBoxLayout()
        command_bar.setSpacing(7)

        self.undo_button = self._button("Undo", "toolButton")
        self.redo_button = self._button("Redo", "toolButton")
        self.shift_all_button = self._button("Shift all", "toolButton")
        self.shift_selected_button = self._button("Shift selected", "toolButton")
        self.split_button = self._button("Split cue", "toolButton")
        self.merge_button = self._button("Merge cues", "toolButton")
        self.delete_button = self._button("Delete", "toolButton")
        self.validate_button = self._button("Validate", "toolButton")

        self.undo_button.clicked.connect(self.undo_stack.undo)
        self.redo_button.clicked.connect(self.undo_stack.redo)
        self.shift_all_button.clicked.connect(lambda: self.shift_subtitles(False))
        self.shift_selected_button.clicked.connect(lambda: self.shift_subtitles(True))
        self.split_button.clicked.connect(self.split_subtitle)
        self.merge_button.clicked.connect(self.merge_subtitles)
        self.delete_button.clicked.connect(self.delete_selected)
        self.validate_button.clicked.connect(self.refresh_diagnostics)

        for button in (
            self.undo_button,
            self.redo_button,
            self.shift_all_button,
            self.shift_selected_button,
            self.split_button,
            self.merge_button,
            self.delete_button,
            self.validate_button,
        ):
            command_bar.addWidget(button)

        command_bar.addStretch(1)
        self.cue_count_label = QLabel("0 cues")
        self.cue_count_label.setObjectName("mutedText")
        command_bar.addWidget(self.cue_count_label)
        root.addLayout(command_bar)

        search_bar = QHBoxLayout()
        search_bar.setSpacing(8)
        search_label = QLabel("FIND")
        search_label.setObjectName("eyebrow")
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search subtitle text…")
        self.replace_edit = QLineEdit()
        self.replace_edit.setPlaceholderText("Replace with…")
        self.find_button = self._button("Find next", "smallButton")
        self.replace_button = self._button("Replace", "smallButton")
        self.replace_all_button = self._button("Replace all", "smallButton")
        self.find_button.clicked.connect(self.find_next)
        self.replace_button.clicked.connect(self.replace_current)
        self.replace_all_button.clicked.connect(self.replace_all)
        self.search_edit.returnPressed.connect(self.find_next)
        search_bar.addWidget(search_label)
        search_bar.addWidget(self.search_edit, 2)
        search_bar.addWidget(self.replace_edit, 2)
        search_bar.addWidget(self.find_button)
        search_bar.addWidget(self.replace_button)
        search_bar.addWidget(self.replace_all_button)
        root.addLayout(search_bar)

        main_splitter = QSplitter(Qt.Orientation.Vertical)
        upper_splitter = QSplitter(Qt.Orientation.Horizontal)

        table_panel = QFrame()
        table_panel.setObjectName("panel")
        table_layout = QVBoxLayout(table_panel)
        table_layout.setContentsMargins(12, 10, 12, 12)
        table_layout.setSpacing(8)

        table_heading = QHBoxLayout()
        table_title = QLabel("SUBTITLE CUES")
        table_title.setObjectName("sectionTitle")
        table_hint = QLabel("Edit timing directly · double-click text to edit")
        table_hint.setObjectName("mutedText")
        table_heading.addWidget(table_title)
        table_heading.addStretch(1)
        table_heading.addWidget(table_hint)
        table_layout.addLayout(table_heading)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["#", "START", "END", "DURATION", "SUBTITLE TEXT"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.SelectedClicked
        )
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(True)
        self.table.setSortingEnabled(False)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 48)
        self.table.setColumnWidth(1, 122)
        self.table.setColumnWidth(2, 122)
        self.table.setColumnWidth(3, 104)
        self.table.cellChanged.connect(self._on_cell_changed)
        self.table.cellDoubleClicked.connect(self._edit_subtitle_text)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.currentCellChanged.connect(self._current_cell_changed)
        table_layout.addWidget(self.table)

        side_panel = QWidget()
        side_layout = QVBoxLayout(side_panel)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.setSpacing(10)

        preview_panel = QFrame()
        preview_panel.setObjectName("panel")
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(14, 12, 14, 14)
        preview_layout.setSpacing(9)

        preview_header = QHBoxLayout()
        preview_title = QLabel("SUBTITLE PREVIEW")
        preview_title.setObjectName("sectionTitle")
        self.preview_badge = QLabel("LIVE")
        self.preview_badge.setObjectName("liveBadge")
        preview_header.addWidget(preview_title)
        preview_header.addStretch(1)
        preview_header.addWidget(self.preview_badge)
        preview_layout.addLayout(preview_header)

        self.preview_meta = QLabel("Select a cue to preview")
        self.preview_meta.setObjectName("mutedText")
        preview_layout.addWidget(self.preview_meta)

        self.preview_canvas = QFrame()
        self.preview_canvas.setObjectName("previewCanvas")
        preview_canvas_layout = QVBoxLayout(self.preview_canvas)
        preview_canvas_layout.setContentsMargins(18, 20, 18, 20)
        preview_canvas_layout.addStretch(1)
        self.preview_text = QLabel("Your subtitle will appear here")
        self.preview_text.setObjectName("previewText")
        self.preview_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_text.setWordWrap(True)
        self.preview_text.setMinimumHeight(90)
        preview_canvas_layout.addWidget(self.preview_text)
        preview_canvas_layout.addStretch(1)
        preview_layout.addWidget(self.preview_canvas)

        preview_footer = QLabel("Preview reflects the selected subtitle cue")
        preview_footer.setObjectName("mutedText")
        preview_layout.addWidget(preview_footer)
        side_layout.addWidget(preview_panel, 1)

        diagnostics_panel = QFrame()
        diagnostics_panel.setObjectName("panel")
        diagnostics_layout = QVBoxLayout(diagnostics_panel)
        diagnostics_layout.setContentsMargins(14, 12, 14, 12)
        diagnostics_layout.setSpacing(8)

        diagnostics_header = QHBoxLayout()
        diagnostics_title = QLabel("VALIDATION")
        diagnostics_title.setObjectName("sectionTitle")
        self.issue_count_label = QLabel("No issues")
        self.issue_count_label.setObjectName("mutedText")
        diagnostics_header.addWidget(diagnostics_title)
        diagnostics_header.addStretch(1)
        diagnostics_header.addWidget(self.issue_count_label)
        diagnostics_layout.addLayout(diagnostics_header)

        self.issues_list = QListWidget()
        self.issues_list.setMinimumHeight(130)
        self.issues_list.itemClicked.connect(self._issue_clicked)
        diagnostics_layout.addWidget(self.issues_list)
        side_layout.addWidget(diagnostics_panel, 1)

        upper_splitter.addWidget(table_panel)
        upper_splitter.addWidget(side_panel)
        upper_splitter.setStretchFactor(0, 7)
        upper_splitter.setStretchFactor(1, 3)
        upper_splitter.setSizes([980, 390])

        timeline_panel = QFrame()
        timeline_panel.setObjectName("panel")
        timeline_layout = QVBoxLayout(timeline_panel)
        timeline_layout.setContentsMargins(12, 10, 12, 10)
        timeline_layout.setSpacing(7)

        timeline_header = QHBoxLayout()
        timeline_title = QLabel("TIMELINE")
        timeline_title.setObjectName("sectionTitle")
        timeline_hint = QLabel("Select a block to jump to its cue")
        timeline_hint.setObjectName("mutedText")
        timeline_header.addWidget(timeline_title)
        timeline_header.addStretch(1)
        timeline_header.addWidget(timeline_hint)
        timeline_layout.addLayout(timeline_header)

        self.timeline = TimelineWidget()
        self.timeline.subtitleClicked.connect(self._select_row)
        self.timeline_scroll = QScrollArea()
        self.timeline_scroll.setWidgetResizable(True)
        self.timeline_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.timeline_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.timeline_scroll.setWidget(self.timeline)
        timeline_layout.addWidget(self.timeline_scroll)

        main_splitter.addWidget(upper_splitter)
        main_splitter.addWidget(timeline_panel)
        main_splitter.setStretchFactor(0, 7)
        main_splitter.setStretchFactor(1, 3)
        main_splitter.setSizes([590, 230])
        root.addWidget(main_splitter, 1)

        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready")

        self.undo_button.setEnabled(False)
        self.redo_button.setEnabled(False)
        self.undo_stack.canUndoChanged.connect(self.undo_button.setEnabled)
        self.undo_stack.canRedoChanged.connect(self.redo_button.setEnabled)

    def _build_actions(self):
        file_menu = self.menuBar().addMenu("File")
        edit_menu = self.menuBar().addMenu("Edit")
        tools_menu = self.menuBar().addMenu("Tools")
        help_menu = self.menuBar().addMenu("Help")

        self._add_action(file_menu, "Open…", "Ctrl+O", self.open_file)
        self._add_action(file_menu, "Save", "Ctrl+S", self.save_file)
        self._add_action(file_menu, "Save As…", "Ctrl+Shift+S", self.save_as)
        self._add_action(file_menu, "Export…", "Ctrl+E", self.export_dialog)
        file_menu.addSeparator()
        self._add_action(file_menu, "Exit", "Alt+F4", self.close)

        self._add_action(edit_menu, "Undo", "Ctrl+Z", self.undo_stack.undo)
        self._add_action(edit_menu, "Redo", "Ctrl+Y", self.undo_stack.redo)
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Split cue", "Ctrl+Shift+M", self.split_subtitle)
        self._add_action(edit_menu, "Merge selected cues", "Ctrl+M", self.merge_subtitles)
        self._add_action(edit_menu, "Delete selected cues", "Delete", self.delete_selected)
        self._add_action(edit_menu, "Select all cues", "Ctrl+A", self.table.selectAll)

        self._add_action(tools_menu, "Shift all cues…", "Ctrl+Shift+L", lambda: self.shift_subtitles(False))
        self._add_action(tools_menu, "Shift selected cues…", "Ctrl+Shift+K", lambda: self.shift_subtitles(True))
        self._add_action(tools_menu, "Validate subtitles", "F7", self.refresh_diagnostics)
        self._add_action(tools_menu, "Find", "Ctrl+F", self.search_edit.setFocus)
        self._add_action(tools_menu, "Replace", "Ctrl+H", self.replace_edit.setFocus)

        self._add_action(help_menu, "About Subtitle Studio", "", self.show_about)

    def _add_action(self, menu, title, shortcut, callback):
        action = QAction(title, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(callback)
        menu.addAction(action)
        return action

    def _button(self, text, style_name):
        button = QPushButton(text)
        button.setObjectName(style_name)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _stylesheet(self):
        return "\n".join([
            'QMainWindow, QWidget {',
            '    background: #0a1220;',
            '    color: #e7eef8;',
            '    font-family: Inter, "Segoe UI", sans-serif;',
            '    font-size: 10pt;',
            '}',
            'QMenuBar { background: #0d1727; color: #aebed2; border-bottom: 1px solid #1d2b40; padding: 4px 8px; }',
            'QMenuBar::item { padding: 6px 10px; background: transparent; }',
            'QMenuBar::item:selected, QMenu::item:selected { background: #1b2d47; color: #ffffff; }',
            'QMenu { background: #111d2e; color: #e7eef8; border: 1px solid #2a3b54; padding: 5px; }',
            'QMenu::item { padding: 7px 28px 7px 12px; }',
            'QLabel#brand { color: #f3f7ff; font-size: 17pt; font-weight: 800; letter-spacing: 2px; }',
            'QLabel#mutedText { color: #8296b1; font-size: 8.5pt; }',
            'QLabel#fileLabel { color: #a9bbd2; background: #111e30; border: 1px solid #25364d; border-radius: 7px; padding: 8px 12px; }',
            'QLabel#eyebrow { color: #6e87a6; font-size: 8pt; font-weight: 800; letter-spacing: 1.2px; }',
            'QLabel#sectionTitle { color: #dfe9f7; font-size: 9pt; font-weight: 800; letter-spacing: 1px; }',
            'QLabel#liveBadge { color: #75e0c7; background: #12332f; border: 1px solid #205a50; border-radius: 8px; padding: 3px 8px; font-size: 7.5pt; font-weight: 800; }',
            'QFrame#panel { background: #101b2c; border: 1px solid #213149; border-radius: 10px; }',
            'QFrame#previewCanvas { background: #050a12; border: 1px solid #26374f; border-radius: 8px; }',
            'QLabel#previewText { color: #f5f7fb; font-size: 16pt; font-weight: 600; }',
            'QPushButton { border: 1px solid #2a3c56; border-radius: 7px; padding: 8px 13px; color: #dce7f5; background: #17263a; font-weight: 600; }',
            'QPushButton:hover { background: #203550; border-color: #3e5e84; }',
            'QPushButton:pressed { background: #122034; }',
            'QPushButton:disabled { color: #52657e; background: #111b2a; border-color: #1d2a3d; }',
            'QPushButton#primaryButton { color: #ffffff; background: #3979e8; border: 1px solid #4c8bfa; }',
            'QPushButton#primaryButton:hover { background: #4a89f3; }',
            'QPushButton#toolButton { background: #132238; padding: 7px 11px; }',
            'QPushButton#smallButton { padding: 7px 11px; background: #16263b; }',
            'QLineEdit { background: #0b1524; border: 1px solid #273951; border-radius: 7px; padding: 8px 10px; color: #e7eef8; selection-background-color: #3979e8; }',
            'QLineEdit:focus { border-color: #4b89f1; }',
            'QTableWidget { background: #0d1828; alternate-background-color: #101d30; border: 1px solid #22344d; border-radius: 7px; color: #dce7f5; selection-background-color: #1d4779; selection-color: #ffffff; outline: none; }',
            'QTableWidget::item { padding: 6px 8px; border-bottom: 1px solid #1b2a3e; }',
            'QTableWidget::item:selected { background: #1b4778; }',
            'QHeaderView::section { background: #142238; color: #8198b6; border: none; border-bottom: 1px solid #2a3d57; padding: 9px 8px; font-size: 8pt; font-weight: 800; letter-spacing: 0.8px; }',
            'QListWidget { background: #0c1727; border: 1px solid #22344d; border-radius: 7px; padding: 4px; outline: none; }',
            'QListWidget::item { padding: 7px 8px; border-radius: 5px; }',
            'QListWidget::item:selected { background: #1b4778; }',
            'QScrollArea { border: none; background: transparent; }',
            'QScrollBar:vertical { background: #0c1727; width: 10px; margin: 2px; }',
            'QScrollBar::handle:vertical { background: #314761; border-radius: 5px; min-height: 24px; }',
            'QScrollBar:horizontal { background: #0c1727; height: 10px; margin: 2px; }',
            'QScrollBar::handle:horizontal { background: #314761; border-radius: 5px; min-width: 24px; }',
            'QStatusBar { background: #0d1727; color: #8ea3bd; border-top: 1px solid #1e2d42; }',
            'QSplitter::handle { background: #0a1220; }',
        ])

    def _update_window_title(self, clean=None):
        name = Path(self.file_path).name if self.file_path else "Untitled"
        marker = "" if self.undo_stack.isClean() else " •"
        self.setWindowTitle(f"{name}{marker} — Subtitle Studio")
        if self.file_path:
            self.file_label.setText(f"{name}  ·  {self.file_format.upper()}")
        else:
            self.file_label.setText("No file open")

    def _read_table_snapshot(self):
        result = []
        for row in range(self.table.rowCount()):
            start_item = self.table.item(row, 1)
            end_item = self.table.item(row, 2)
            text_item = self.table.item(row, 4)
            previous = self._last_snapshot[row] if row < len(self._last_snapshot) else None
            result.append(
                Subtitle(
                    start_item.text() if start_item else "",
                    end_item.text() if end_item else "",
                    text_item.text() if text_item else "",
                    previous.identifier if previous else "",
                    previous.settings if previous else "",
                )
            )
        return result

    def apply_snapshot(self, snapshot, selected_row=-1):
        self._loading = True
        self.subtitles = deepcopy(snapshot)
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.subtitles))

        for row, subtitle in enumerate(self.subtitles):
            start_ms = parse_timestamp(subtitle.start)
            end_ms = parse_timestamp(subtitle.end)
            duration = ""
            if start_ms is not None and end_ms is not None:
                duration = format_timestamp(max(0, end_ms - start_ms), ",")

            values = [
                f"{row + 1:03d}",
                subtitle.start,
                subtitle.end,
                duration,
                subtitle.text,
            ]

            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column in (0, 3, 4):
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if column in (0, 3):
                    item.setForeground(QColor("#7186a1"))
                elif column in (1, 2):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, column, item)

            self.table.setRowHeight(row, 42)

        self.table.blockSignals(False)
        self._last_snapshot = deepcopy(self.subtitles)
        self.timeline.set_data(self.subtitles, selected_row)
        self.cue_count_label.setText(f"{len(self.subtitles)} cues")
        self._loading = False

        if selected_row >= 0 and selected_row < len(self.subtitles):
            self.table.selectRow(selected_row)
            self.table.setCurrentCell(selected_row, 4)
        elif self.subtitles and self.table.currentRow() < 0:
            self.table.setCurrentCell(0, 4)

        self._selection_changed()
        self.refresh_diagnostics()
        self._update_window_title()

    def _on_cell_changed(self, row, column):
        if self._loading or column not in (1, 2):
            return

        before = deepcopy(self._last_snapshot)
        after = self._read_table_snapshot()
        if before != after:
            self.undo_stack.push(SnapshotCommand(self, before, after, "Edit subtitle", row))

    def _edit_subtitle_text(self, row, column):
        if column != 4 or row < 0 or row >= len(self.subtitles):
            return

        current = self.subtitles[row].text
        updated, accepted = QInputDialog.getMultiLineText(
            self,
            "Edit subtitle text",
            "Subtitle text:",
            current,
        )
        if not accepted or updated == current:
            return

        after = deepcopy(self.subtitles)
        after[row].text = updated
        self.undo_stack.push(SnapshotCommand(self, self.subtitles, after, "Edit subtitle text", row))

    def _selection_changed(self):
        row = self.table.currentRow()
        self.timeline.set_selected_row(row)
        self.update_preview()

    def _current_cell_changed(self, current_row, current_column, previous_row, previous_column):
        self.timeline.set_selected_row(current_row)
        self.update_preview()

    def update_preview(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.subtitles):
            self.preview_meta.setText("Select a cue to preview")
            self.preview_text.setText("Your subtitle will appear here")
            return

        subtitle = self.subtitles[row]
        self.preview_meta.setText(f"CUE {row + 1:03d}   {subtitle.start}  →  {subtitle.end}")
        self.preview_text.setText(subtitle.text if subtitle.text.strip() else " ")
        self.timeline.set_selected_row(row)

    def selected_rows(self):
        return sorted({index.row() for index in self.table.selectionModel().selectedRows()})

    def _select_row(self, row):
        if 0 <= row < self.table.rowCount():
            self.table.clearSelection()
            self.table.selectRow(row)
            self.table.setCurrentCell(row, 4)
            self.table.scrollToItem(self.table.item(row, 4))

    def _issue_clicked(self, item):
        row = item.data(Qt.ItemDataRole.UserRole)
        if row is not None:
            self._select_row(row)

    def refresh_diagnostics(self):
        issues = validate_subtitles(self.subtitles)
        self.issues_list.clear()

        errors = sum(1 for issue in issues if issue[1] == "error")
        warnings = sum(1 for issue in issues if issue[1] == "warning")

        for row, severity, message in issues:
            prefix = "ERROR" if severity == "error" else "WARNING"
            item = QListWidgetItem(f"{prefix}   Cue {row + 1:03d}   {message}")
            item.setData(Qt.ItemDataRole.UserRole, row)
            item.setForeground(QColor("#ff858d" if severity == "error" else "#f0bd72"))
            self.issues_list.addItem(item)

        if not issues:
            item = QListWidgetItem("✓   No timing or text issues detected")
            item.setForeground(QColor("#72d7b9"))
            self.issues_list.addItem(item)

        if errors or warnings:
            self.issue_count_label.setText(f"{errors} errors  ·  {warnings} warnings")
        else:
            self.issue_count_label.setText("No issues")

        self.statusBar().showMessage(
            f"Validation complete — {errors} errors, {warnings} warnings",
            3500,
        )
        return issues

    def open_file(self):
        if not self._maybe_save():
            return

        path, selected_filter = QFileDialog.getOpenFileName(
            self,
            "Open subtitle file",
            "",
            "Subtitle files (*.srt *.vtt);;SubRip (*.srt);;WebVTT (*.vtt);;All files (*)",
        )
        if not path:
            return

        try:
            file_format = "vtt" if Path(path).suffix.lower() == ".vtt" else "srt"
            content = Path(path).read_text(encoding="utf-8-sig")
            subtitles = parse_file_content(content, file_format)
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "Could not open file", str(error))
            return

        self.file_path = path
        self.file_format = file_format
        self.undo_stack.clear()
        self.apply_snapshot(subtitles)
        self.undo_stack.setClean()
        self._update_window_title()
        self.statusBar().showMessage(f"Opened {Path(path).name} · {len(subtitles)} cues", 5000)

    def _maybe_save(self):
        if self.undo_stack.isClean() or not self.subtitles:
            return True

        answer = QMessageBox.warning(
            self,
            "Unsaved changes",
            "This subtitle document has unsaved changes.",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )

        if answer == QMessageBox.StandardButton.Save:
            return self.save_file()
        if answer == QMessageBox.StandardButton.Discard:
            return True
        return False

    def save_file(self):
        if not self.file_path:
            return self.save_as()
        return self._write_file(self.file_path, self.file_format, mark_clean=True)

    def save_as(self):
        extension = ".vtt" if self.file_format == "vtt" else ".srt"
        file_filter = "WebVTT (*.vtt)" if self.file_format == "vtt" else "SubRip (*.srt)"
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Save subtitle file",
            f"subtitles{extension}",
            "SubRip (*.srt);;WebVTT (*.vtt)",
        )
        if not path:
            return False

        suffix = Path(path).suffix.lower()
        target_format = "vtt" if suffix == ".vtt" or (not suffix and "WebVTT" in selected_filter) else "srt"
        if suffix not in {".srt", ".vtt"}:
            path = str(Path(path).with_suffix(".vtt" if target_format == "vtt" else ".srt"))

        if self._write_file(path, target_format, mark_clean=True):
            self.file_path = path
            self.file_format = target_format
            self._update_window_title()
            return True
        return False

    def export_dialog(self):
        default_extension = ".vtt" if self.file_format == "vtt" else ".srt"
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export subtitles",
            f"subtitles{default_extension}",
            "SubRip (*.srt);;WebVTT (*.vtt)",
        )
        if not path:
            return

        suffix = Path(path).suffix.lower()
        target_format = "vtt" if suffix == ".vtt" or (not suffix and "WebVTT" in selected_filter) else "srt"
        if suffix not in {".srt", ".vtt"}:
            path = str(Path(path).with_suffix(".vtt" if target_format == "vtt" else ".srt"))

        self._write_file(path, target_format, mark_clean=False)

    def _write_file(self, path, target_format, mark_clean):
        issues = validate_subtitles(self.subtitles)
        errors = [issue for issue in issues if issue[1] == "error"]
        warnings = [issue for issue in issues if issue[1] == "warning"]

        if errors:
            QMessageBox.critical(
                self,
                "Export blocked",
                f"Fix {len(errors)} timestamp error(s) before exporting. Use the Validation panel to locate them.",
            )
            self.refresh_diagnostics()
            return False

        if warnings:
            answer = QMessageBox.question(
                self,
                "Validation warnings",
                f"There are {len(warnings)} warning(s), including overlaps or empty cues. Export anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False

        try:
            content = serialize_file_content(self.subtitles, target_format)
            Path(path).write_text(content, encoding="utf-8", newline="\n")
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Could not export file", str(error))
            return False

        if mark_clean:
            self.undo_stack.setClean()
        self.statusBar().showMessage(f"Exported {Path(path).name}", 5000)
        return True

    def shift_subtitles(self, selected_only):
        rows = self.selected_rows() if selected_only else list(range(len(self.subtitles)))
        if not rows:
            QMessageBox.information(self, "Shift subtitles", "Select one or more subtitle cues first.")
            return

        duration_text, accepted = QInputDialog.getText(
            self,
            "Shift subtitles",
            "Enter a signed duration (example: 00:00:01.250 or -00:00:00.500):",
            text="00:00:01.000",
        )
        if not accepted:
            return

        delta = parse_duration(duration_text)
        if delta is None:
            QMessageBox.warning(self, "Invalid duration", "Use HH:MM:SS.mmm or MM:SS.mmm.")
            return

        after = deepcopy(self.subtitles)
        for row in rows:
            start = parse_timestamp(after[row].start)
            end = parse_timestamp(after[row].end)
            if start is None or end is None:
                QMessageBox.warning(self, "Invalid cue", f"Cue {row + 1} has an invalid timestamp.")
                return
            new_start = start + delta
            new_end = end + delta
            if new_start < 0 or new_end <= new_start:
                QMessageBox.warning(self, "Shift out of range", f"Shifting cue {row + 1} would create an invalid time range.")
                return
            after[row].start = format_timestamp(new_start, ",")
            after[row].end = format_timestamp(new_end, ",")

        label = "Shift selected cues" if selected_only else "Shift all cues"
        self.undo_stack.push(SnapshotCommand(self, self.subtitles, after, label, rows[0]))
        self.statusBar().showMessage(f"Shifted {len(rows)} cue(s)", 3500)

    def split_subtitle(self):
        rows = self.selected_rows()
        if len(rows) != 1:
            QMessageBox.information(self, "Split cue", "Select exactly one subtitle cue to split.")
            return

        row = rows[0]
        subtitle = self.subtitles[row]
        start = parse_timestamp(subtitle.start)
        end = parse_timestamp(subtitle.end)
        if start is None or end is None or end - start < 2:
            QMessageBox.warning(self, "Cannot split cue", "This cue needs a valid time range to split.")
            return

        midpoint = start + (end - start) // 2
        split_text, accepted = QInputDialog.getText(
            self,
            "Split cue",
            "Enter the timestamp where the first cue should end:",
            text=format_timestamp(midpoint, ","),
        )
        if not accepted:
            return

        split_ms = parse_timestamp(split_text)
        if split_ms is None or not start < split_ms < end:
            QMessageBox.warning(self, "Invalid split time", "The split time must be between the cue's start and end.")
            return

        first_text, second_text = self._split_text(subtitle.text)
        first = Subtitle(
            format_timestamp(start, ","),
            format_timestamp(split_ms, ","),
            first_text,
            subtitle.identifier,
            subtitle.settings,
        )
        second = Subtitle(
            format_timestamp(split_ms, ","),
            format_timestamp(end, ","),
            second_text,
            "",
            subtitle.settings,
        )

        after = deepcopy(self.subtitles)
        after[row:row + 1] = [first, second]
        self.undo_stack.push(SnapshotCommand(self, self.subtitles, after, "Split subtitle cue", row))
        self.statusBar().showMessage("Subtitle cue split", 3000)

    def _split_text(self, value):
        words = value.split()
        if len(words) < 2:
            midpoint = max(1, len(value) // 2)
            return value[:midpoint].strip(), value[midpoint:].strip()

        target = len(value) / 2
        best_index = 1
        best_distance = float("inf")
        for index in range(1, len(words)):
            left = " ".join(words[:index])
            distance = abs(len(left) - target)
            if distance < best_distance:
                best_distance = distance
                best_index = index

        return " ".join(words[:best_index]), " ".join(words[best_index:])

    def merge_subtitles(self):
        rows = self.selected_rows()
        if len(rows) != 2:
            QMessageBox.information(self, "Merge cues", "Select exactly two adjacent subtitle cues.")
            return

        first_row, second_row = rows
        if second_row != first_row + 1:
            QMessageBox.warning(self, "Merge cues", "The selected cues must be next to each other in the table.")
            return

        first = self.subtitles[first_row]
        second = self.subtitles[second_row]
        first_start = parse_timestamp(first.start)
        second_start = parse_timestamp(second.start)
        first_end = parse_timestamp(first.end)
        second_end = parse_timestamp(second.end)

        if None in (first_start, second_start, first_end, second_end):
            QMessageBox.warning(self, "Merge cues", "Both cues need valid timestamps before they can be merged.")
            return

        merged_start = min(first_start, second_start)
        merged_end = max(first_end, second_end)
        merged_text = "\n".join(part for part in (first.text.strip(), second.text.strip()) if part)
        merged = Subtitle(
            format_timestamp(merged_start, ","),
            format_timestamp(merged_end, ","),
            merged_text,
            first.identifier,
            first.settings,
        )

        after = deepcopy(self.subtitles)
        after[first_row:second_row + 1] = [merged]
        self.undo_stack.push(SnapshotCommand(self, self.subtitles, after, "Merge subtitle cues", first_row))
        self.statusBar().showMessage("Subtitle cues merged", 3000)

    def delete_selected(self):
        rows = self.selected_rows()
        if not rows:
            return

        after = deepcopy(self.subtitles)
        for row in reversed(rows):
            del after[row]

        selected_row = min(rows[0], len(after) - 1)
        self.undo_stack.push(SnapshotCommand(self, self.subtitles, after, "Delete subtitle cues", selected_row))

    def find_next(self):
        query = self.search_edit.text()
        if not query:
            return

        count = len(self.subtitles)
        if not count:
            return

        current = self.table.currentRow()
        start = (current + 1) % count
        for offset in range(count):
            row = (start + offset) % count
            if query.casefold() in self.subtitles[row].text.casefold():
                self._select_row(row)
                self.statusBar().showMessage(f"Match in cue {row + 1}", 2500)
                return

        self.statusBar().showMessage("No matching subtitle text found", 3000)

    def replace_current(self):
        query = self.search_edit.text()
        replacement = self.replace_edit.text()
        if not query:
            return

        row = self.table.currentRow()
        if row < 0 or row >= len(self.subtitles) or query.casefold() not in self.subtitles[row].text.casefold():
            self.find_next()
            row = self.table.currentRow()

        if row < 0 or row >= len(self.subtitles):
            return

        subtitle = self.subtitles[row]
        updated_text = self._replace_case_insensitive(subtitle.text, query, replacement, 1)
        if updated_text == subtitle.text:
            return

        after = deepcopy(self.subtitles)
        after[row].text = updated_text
        self.undo_stack.push(SnapshotCommand(self, self.subtitles, after, "Replace subtitle text", row))

    def replace_all(self):
        query = self.search_edit.text()
        replacement = self.replace_edit.text()
        if not query:
            return

        after = deepcopy(self.subtitles)
        count = 0
        for subtitle in after:
            updated = self._replace_case_insensitive(subtitle.text, query, replacement)
            if updated != subtitle.text:
                count += subtitle.text.casefold().count(query.casefold())
                subtitle.text = updated

        if not count:
            self.statusBar().showMessage("No matching subtitle text found", 3000)
            return

        self.undo_stack.push(SnapshotCommand(self, self.subtitles, after, "Replace all subtitle text"))
        self.statusBar().showMessage(f"Replaced {count} occurrence(s)", 3500)

    def _replace_case_insensitive(self, text, query, replacement, limit=0):
        import re
        pattern = re.compile(re.escape(query), re.IGNORECASE)
        return pattern.sub(lambda match: replacement, text, count=limit)

    def show_about(self):
        QMessageBox.about(
            self,
            "About Subtitle Studio",
            "Subtitle Studio is a focused subtitle editing workstation for SRT and WebVTT files.\n\n"
            "Edit cue timing and text, inspect the timeline, validate timing issues, and export clean subtitle files.",
        )

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [url.toLocalFile() for url in event.mimeData().urls()]
            if any(Path(path).suffix.lower() in {".srt", ".vtt"} for path in paths):
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls()]
        path = next((path for path in paths if Path(path).suffix.lower() in {".srt", ".vtt"}), None)
        if path:
            if not self._maybe_save():
                return
            try:
                file_format = "vtt" if Path(path).suffix.lower() == ".vtt" else "srt"
                content = Path(path).read_text(encoding="utf-8-sig")
                subtitles = parse_file_content(content, file_format)
            except (OSError, UnicodeError) as error:
                QMessageBox.critical(self, "Could not open file", str(error))
                return

            self.file_path = path
            self.file_format = file_format
            self.undo_stack.clear()
            self.apply_snapshot(subtitles)
            self.undo_stack.setClean()
            self.statusBar().showMessage(f"Opened {Path(path).name} · {len(subtitles)} cues", 5000)
            event.acceptProposedAction()

    def closeEvent(self, event):
        if self._maybe_save():
            event.accept()
        else:
            event.ignore()


def run():
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Subtitle Studio")
    app.setOrganizationName("Subtitle Studio")
    app.setStyle("Fusion")
    app.setFont(QFont("Inter", 10))
    window = MainWindow()
    window.show()
    return app.exec()
