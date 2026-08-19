"""Preferences dialog for FlashFind for Anki."""

from typing import Dict, Any

from aqt import mw
from aqt.qt import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QSpinBox, QDoubleSpinBox, QCheckBox, QComboBox,
    QPushButton, QGroupBox, QFormLayout, QDialogButtonBox,
    QMessageBox
)


class PreferencesDialog(QDialog):
    """Settings dialog for configuring FlashFind."""

    def __init__(self, config: Dict[str, Any], addon_module: str, parent=None):
        super().__init__(parent or mw)
        self.config = config.copy()
        self.addon_module = addon_module
        self.setWindowTitle("FlashFind Preferences")
        self.setMinimumWidth(500)
        self._setup_ui()
        self._load_values()

    def _setup_ui(self):
        """Build the preferences UI."""
        layout = QVBoxLayout()
        layout.setSpacing(16)

        # Search Settings
        search_group = QGroupBox("Search Settings")
        search_layout = QFormLayout()

        self.hotkey_input = QLineEdit()
        self.hotkey_input.setPlaceholderText("e.g. Ctrl+O")
        search_layout.addRow("Global hotkey:", self.hotkey_input)

        self.results_limit_spin = QSpinBox()
        self.results_limit_spin.setRange(10, 200)
        self.results_limit_spin.setSingleStep(10)
        search_layout.addRow("Max results:", self.results_limit_spin)

        self.search_mode_combo = QComboBox()
        self.search_mode_combo.addItems([
            'token_set_ratio',
            'token_sort_ratio',
            'partial_ratio',
            'ratio',
            'WRatio'
        ])
        search_layout.addRow("Fuzzy match mode:", self.search_mode_combo)

        search_group.setLayout(search_layout)
        layout.addWidget(search_group)

        # Field Weighting
        weight_group = QGroupBox("Field Weighting")
        weight_layout = QFormLayout()

        self.boost_first_check = QCheckBox("Boost first field")
        weight_layout.addRow(self.boost_first_check)

        self.first_weight_spin = QDoubleSpinBox()
        self.first_weight_spin.setRange(0.5, 10.0)
        self.first_weight_spin.setSingleStep(0.5)
        self.first_weight_spin.setDecimals(1)
        weight_layout.addRow("First field weight:", self.first_weight_spin)

        self.other_weight_spin = QDoubleSpinBox()
        self.other_weight_spin.setRange(0.5, 10.0)
        self.other_weight_spin.setSingleStep(0.5)
        self.other_weight_spin.setDecimals(1)
        weight_layout.addRow("Other fields weight:", self.other_weight_spin)

        weight_group.setLayout(weight_layout)
        layout.addWidget(weight_group)

        # Browser Behavior
        browser_group = QGroupBox("Browser Behavior")
        browser_layout = QFormLayout()

        self.default_action_combo = QComboBox()
        self.default_action_combo.addItem('Open new browser window', 'new_window')
        self.default_action_combo.addItem('Reuse existing browser window', 'reuse_window')
        browser_layout.addRow("Default action (Enter):", self.default_action_combo)

        self.secondary_action_combo = QComboBox()
        self.secondary_action_combo.addItem('Open new browser window', 'new_window')
        self.secondary_action_combo.addItem('Reuse existing browser window', 'reuse_window')
        browser_layout.addRow("Secondary action (Ctrl+Enter):", self.secondary_action_combo)

        browser_group.setLayout(browser_layout)
        layout.addWidget(browser_group)

        # Display Options
        display_group = QGroupBox("Display Options")
        display_layout = QFormLayout()

        self.show_deck_check = QCheckBox("Show deck name")
        display_layout.addRow(self.show_deck_check)

        self.show_tags_check = QCheckBox("Show tags")
        display_layout.addRow(self.show_tags_check)

        self.excerpt_length_spin = QSpinBox()
        self.excerpt_length_spin.setRange(20, 200)
        self.excerpt_length_spin.setSingleStep(10)
        display_layout.addRow("Excerpt length:", self.excerpt_length_spin)

        display_group.setLayout(display_layout)
        layout.addWidget(display_group)

        # Indexing
        index_group = QGroupBox("Indexing")
        index_layout = QFormLayout()

        self.refresh_interval_spin = QSpinBox()
        self.refresh_interval_spin.setRange(5, 1440)
        self.refresh_interval_spin.setSingleStep(5)
        self.refresh_interval_spin.setSuffix(" min")
        index_layout.addRow("Auto-refresh interval:", self.refresh_interval_spin)

        index_group.setLayout(index_layout)
        layout.addWidget(index_group)

        # HTTP API Server
        http_group = QGroupBox("HTTP API Server")
        http_layout = QFormLayout()

        self.http_enabled_check = QCheckBox("Enable HTTP server")
        http_layout.addRow(self.http_enabled_check)

        self.http_port_spin = QSpinBox()
        self.http_port_spin.setRange(1024, 65535)
        self.http_port_spin.setSingleStep(1)
        http_layout.addRow("Port:", self.http_port_spin)

        http_info = QLabel(
            "External tools can query FlashFind via:<br>"
            "<code>http://127.0.0.1:&lt;port&gt;/search?q=your+query</code>"
        )
        http_info.setStyleSheet("QLabel { color: #888888; font-size: 11px; }")
        http_info.setWordWrap(True)
        http_layout.addRow(http_info)

        http_group.setLayout(http_layout)
        layout.addWidget(http_group)

        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self._save)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self.setLayout(layout)

    def _load_values(self):
        """Load current config values into UI."""
        self.hotkey_input.setText(self.config.get('hotkey', 'Ctrl+O'))
        self.results_limit_spin.setValue(self.config.get('results_limit', 50))

        mode = self.config.get('search_mode', 'token_set_ratio')
        idx = self.search_mode_combo.findText(mode)
        if idx >= 0:
            self.search_mode_combo.setCurrentIndex(idx)

        self.boost_first_check.setChecked(
            self.config.get('boost_first_field', True)
        )
        self.first_weight_spin.setValue(
            self.config.get('first_field_weight', 2.0)
        )
        self.other_weight_spin.setValue(
            self.config.get('other_field_weight', 1.0)
        )

        default_action = self.config.get('default_browser_action', 'new_window')
        for i in range(self.default_action_combo.count()):
            if self.default_action_combo.itemData(i) == default_action:
                self.default_action_combo.setCurrentIndex(i)
                break

        secondary_action = self.config.get('secondary_browser_action', 'reuse_window')
        for i in range(self.secondary_action_combo.count()):
            if self.secondary_action_combo.itemData(i) == secondary_action:
                self.secondary_action_combo.setCurrentIndex(i)
                break

        self.show_deck_check.setChecked(self.config.get('show_deck_name', True))
        self.show_tags_check.setChecked(self.config.get('show_tags', False))
        self.excerpt_length_spin.setValue(self.config.get('excerpt_length', 80))
        self.refresh_interval_spin.setValue(
            self.config.get('index_refresh_interval_minutes', 30)
        )
        self.http_enabled_check.setChecked(
            self.config.get('http_server_enabled', True)
        )
        self.http_port_spin.setValue(
            self.config.get('http_server_port', 51361)
        )

    def _save(self):
        """Save preferences back to config."""
        self.config['hotkey'] = self.hotkey_input.text().strip() or 'Ctrl+O'
        self.config['results_limit'] = self.results_limit_spin.value()
        self.config['search_mode'] = self.search_mode_combo.currentText()
        self.config['boost_first_field'] = self.boost_first_check.isChecked()
        self.config['first_field_weight'] = self.first_weight_spin.value()
        self.config['other_field_weight'] = self.other_weight_spin.value()
        self.config['default_browser_action'] = self.default_action_combo.currentData()
        self.config['secondary_browser_action'] = self.secondary_action_combo.currentData()
        self.config['show_deck_name'] = self.show_deck_check.isChecked()
        self.config['show_tags'] = self.show_tags_check.isChecked()
        self.config['excerpt_length'] = self.excerpt_length_spin.value()
        self.config['index_refresh_interval_minutes'] = self.refresh_interval_spin.value()
        self.config['http_server_enabled'] = self.http_enabled_check.isChecked()
        self.config['http_server_port'] = self.http_port_spin.value()

        # Save to Anki's config system
        mw.addonManager.writeConfig(self.addon_module, self.config)

        QMessageBox.information(
            self, "Settings Saved",
            "Preferences saved. Some changes may require an Anki restart."
        )
        self.accept()


def show_preferences(mw, addon_module: str):
    """Show the preferences dialog."""
    config = mw.addonManager.getConfig(addon_module)
    dialog = PreferencesDialog(config or {}, addon_module, mw)
    dialog.exec()
