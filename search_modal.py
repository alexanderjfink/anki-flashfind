"""Floating search modal for FlashFind for Anki."""

from typing import Dict, Any, Optional

from aqt import mw
from aqt.qt import (
    Qt, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QWidget, QShortcut, QKeySequence,
    QTimer, pyqtSignal
)

from .search_engine import SearchEngine
from .utils import truncate_text


class ResultItemWidget(QWidget):
    """Custom widget for displaying a search result."""

    def __init__(self, title: str, subtitle: str, score: int, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout()
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(3)

        # Title row with score
        title_layout = QHBoxLayout()
        title_layout.setSpacing(8)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("""
            QLabel {
                color: #e0e0e0;
                font-weight: bold;
                font-size: 14px;
            }
        """)
        self.title_label.setWordWrap(True)
        title_layout.addWidget(self.title_label, 1)

        self.score_label = QLabel(f"{score}")
        self.score_label.setStyleSheet("""
            QLabel {
                color: #888888;
                font-size: 11px;
            }
        """)
        title_layout.addWidget(self.score_label)

        layout.addLayout(title_layout)

        # Subtitle
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setStyleSheet("""
            QLabel {
                color: #999999;
                font-size: 12px;
            }
        """)
        self.subtitle_label.setWordWrap(True)
        layout.addWidget(self.subtitle_label)

        self.setLayout(layout)


class SearchModal(QDialog):
    """Floating search modal similar to FlashFind."""

    result_activated = pyqtSignal(int, str)  # nid, action_type

    def __init__(self, search_engine: SearchEngine, config: Dict[str, Any], parent=None):
        super().__init__(parent or mw)

        self.search_engine = search_engine
        self.config = config
        self.current_results: list = []

        self._setup_ui()
        self._setup_shortcuts()
        self._setup_timer()

    def _setup_ui(self):
        """Configure the modal UI."""
        # Frameless floating window
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)

        # Size
        width = self.config.get('modal_width', 700)
        height = self.config.get('modal_height', 500)
        self.setFixedSize(width, height)

        # Main container with dark theme
        self.container = QWidget(self)
        self.container.setGeometry(0, 0, width, height)
        self.container.setStyleSheet("""
            QWidget {
                background-color: #2b2b2b;
                border: 1px solid #444444;
                border-radius: 8px;
            }
        """)

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Search input
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search your cards...")
        self.search_input.setStyleSheet("""
            QLineEdit {
                background-color: #3a3a3a;
                color: #e0e0e0;
                border: 1px solid #555555;
                border-radius: 6px;
                padding: 10px 14px;
                font-size: 16px;
                selection-background-color: #4a90d9;
            }
            QLineEdit:focus {
                border: 1px solid #4a90d9;
            }
        """)
        layout.addWidget(self.search_input)

        # Results count label
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("""
            QLabel {
                color: #888888;
                font-size: 11px;
                padding-left: 4px;
            }
        """)
        layout.addWidget(self.count_label)

        # Results list
        self.results_list = QListWidget()
        self.results_list.setStyleSheet("""
            QListWidget {
                background-color: #2b2b2b;
                color: #e0e0e0;
                border: none;
                outline: none;
            }
            QListWidget::item {
                border-bottom: 1px solid #3a3a3a;
                padding: 0px;
            }
            QListWidget::item:selected {
                background-color: #3d5a80;
                border-radius: 4px;
            }
            QListWidget::item:hover {
                background-color: #353535;
            }
            QScrollBar:vertical {
                background-color: #2b2b2b;
                width: 8px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background-color: #555555;
                border-radius: 4px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #666666;
            }
        """)
        self.results_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.results_list)

        # Status bar
        self.status_label = QLabel(
            "Enter: open card  |  Ctrl+Enter: alternative  |  Esc: close"
        )
        self.status_label.setStyleSheet("""
            QLabel {
                color: #666666;
                font-size: 11px;
                padding-top: 4px;
            }
        """)
        layout.addWidget(self.status_label)

        # Connect signals
        self.search_input.textChanged.connect(self._on_search_changed)
        self.results_list.itemActivated.connect(self._on_item_activated)

    def _setup_shortcuts(self):
        """Configure keyboard shortcuts."""
        # Up/Down navigation
        self.shortcut_up = QShortcut(QKeySequence("Up"), self)
        self.shortcut_up.activated.connect(self._navigate_up)

        self.shortcut_down = QShortcut(QKeySequence("Down"), self)
        self.shortcut_down.activated.connect(self._navigate_down)

        # Enter - default action
        self.shortcut_enter = QShortcut(QKeySequence("Return"), self)
        self.shortcut_enter.activated.connect(self._do_default_action)

        # Ctrl+Enter - secondary action
        self.shortcut_ctrl_enter = QShortcut(
            QKeySequence("Ctrl+Return"), self
        )
        self.shortcut_ctrl_enter.activated.connect(self._do_secondary_action)

        # Escape to close
        self.shortcut_esc = QShortcut(QKeySequence("Esc"), self)
        self.shortcut_esc.activated.connect(self.close)

    def _setup_timer(self):
        """Setup debounce timer for search."""
        self.debounce_timer = QTimer()
        self.debounce_timer.setSingleShot(True)
        self.debounce_timer.timeout.connect(self._perform_search)

    def _on_search_changed(self, text: str):
        """Handle search input changes with debounce."""
        self.debounce_timer.stop()
        if text.strip():
            self.debounce_timer.start(150)
        else:
            self.results_list.clear()
            self.current_results = []
            self.count_label.setText("")

    def _perform_search(self):
        """Execute the search and display results."""
        query = self.search_input.text().strip()
        if not query:
            return

        self.current_results = self.search_engine.search(query)
        self._display_results()

    def _display_results(self):
        """Render search results in the list."""
        self.results_list.clear()

        if not self.current_results:
            self.count_label.setText("No results found")
            return

        self.count_label.setText(
            f"{len(self.current_results)} result"
            f"{'s' if len(self.current_results) > 1 else ''}"
        )

        for result in self.current_results:
            display = self.search_engine.format_result_display(result)

            item = QListWidgetItem()
            widget = ResultItemWidget(
                display['title'],
                display['subtitle'],
                display['score']
            )

            item.setSizeHint(widget.sizeHint())
            item.setData(Qt.ItemDataRole.UserRole, int(display['nid']))

            self.results_list.addItem(item)
            self.results_list.setItemWidget(item, widget)

        # Select first item
        if self.results_list.count() > 0:
            self.results_list.setCurrentRow(0)

    def _navigate_up(self):
        """Move selection up."""
        current = self.results_list.currentRow()
        if current > 0:
            self.results_list.setCurrentRow(current - 1)

    def _navigate_down(self):
        """Move selection down."""
        current = self.results_list.currentRow()
        if current < self.results_list.count() - 1:
            self.results_list.setCurrentRow(current + 1)

    def _on_item_activated(self, item: QListWidgetItem):
        """Handle item activation (double-click)."""
        self._open_result(item, 'default')

    def _do_default_action(self):
        """Handle Enter key - default browser action."""
        item = self.results_list.currentItem()
        if item:
            self._open_result(item, 'default')

    def _do_secondary_action(self):
        """Handle Ctrl+Enter - secondary browser action."""
        item = self.results_list.currentItem()
        if item:
            self._open_result(item, 'secondary')

    def _open_result(self, item: QListWidgetItem, action_type: str):
        """Open the selected note in the Anki browser."""
        nid = item.data(Qt.ItemDataRole.UserRole)
        if not nid:
            return

        self.result_activated.emit(nid, action_type)
        self._open_in_browser(nid, action_type)
        self.close()

    def _open_in_browser(self, nid: int, action_type: str):
        """Open the Anki browser for a specific note."""
        from aqt.browser import Browser

        if action_type == 'default':
            behavior = self.config.get('default_browser_action', 'new_window')
        else:
            behavior = self.config.get('secondary_browser_action', 'reuse_window')

        search_query = f"nid:{nid}"

        try:
            if behavior == 'reuse_window':
                # Try to reuse existing browser
                browser = getattr(mw, '_flashfind_browser', None)
                if browser and browser.isVisible():
                    browser.search_for(search_query)
                    browser.raise_()
                    browser.activateWindow()
                    return

            # Open new browser window
            browser = Browser(mw)
            browser.show()
            browser.search_for(search_query)

            if behavior == 'reuse_window':
                mw._flashfind_browser = browser

        except Exception as e:
            print(f"FlashFind: Error opening browser: {e}")

    def showEvent(self, event):
        """Center the modal on the main window when shown."""
        super().showEvent(event)

        if mw and mw.isVisible():
            mw_rect = mw.geometry()
            self.move(
                mw_rect.center().x() - self.width() // 2,
                mw_rect.center().y() - self.height() // 2
            )

        self.search_input.setFocus()
        self.search_input.selectAll()

    def keyPressEvent(self, event):
        """Handle key events."""
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)
