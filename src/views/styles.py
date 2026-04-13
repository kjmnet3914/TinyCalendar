"""QSS 다크 테마 스타일시트"""

# ── 컬러 팔레트 ─────────────────────────────────────────
COLORS = {
    "bg_primary":       "#0f0f1a",
    "bg_secondary":     "#1a1a2e",
    "bg_tertiary":      "#16213e",
    "bg_hover":         "#1f2b47",
    "bg_selected":      "#0f3460",
    "accent":           "#e94560",
    "accent_hover":     "#ff6b81",
    "text_primary":     "#e8e8e8",
    "text_secondary":   "#8899aa",
    "text_muted":       "#556677",
    "border":           "#2a2a4a",
    "sunday":           "#ff6b81",
    "saturday":         "#5b9bd5",
    "holiday":          "#ff6b81",
    "today_bg":         "#e94560",
    "success":          "#2ecc71",
    "info":             "#4fc3f7",
    "warning":          "#f39c12",
}

EVENT_COLORS = [
    "#e94560", "#5b9bd5", "#2ecc71", "#f39c12",
    "#9b59b6", "#1abc9c", "#e67e22", "#3498db",
]

C = COLORS  # 축약

DARK_THEME = f"""
/* ══ Global ══ */
QMainWindow {{ background: {C["bg_primary"]}; color: {C["text_primary"]}; }}
QWidget     {{ color: {C["text_primary"]}; font-family: "Malgun Gothic","맑은 고딕",sans-serif; }}

/* ══ ScrollBar ══ */
QScrollBar:vertical {{ background: {C["bg_secondary"]}; width:8px; border-radius:4px; }}
QScrollBar::handle:vertical {{ background: {C["border"]}; border-radius:4px; min-height:30px; }}
QScrollBar::handle:vertical:hover {{ background: {C["text_muted"]}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}

/* ══ Button ══ */
QPushButton {{
    background: {C["bg_tertiary"]}; color: {C["text_primary"]};
    border: 1px solid {C["border"]}; border-radius:6px;
    padding:8px 16px; font-size:13px; font-weight:bold;
}}
QPushButton:hover {{ background: {C["bg_hover"]}; border-color: {C["accent"]}; }}
QPushButton:pressed {{ background: {C["bg_selected"]}; }}
QPushButton#accentButton {{ background: {C["accent"]}; color:white; border:none; }}
QPushButton#accentButton:hover {{ background: {C["accent_hover"]}; }}

/* ══ Labels ══ */
QLabel {{ color: {C["text_primary"]}; background:transparent; }}
QLabel#monthLabel {{ font-size:22px; font-weight:bold; }}
QLabel#sidebarTitle {{ font-size:16px; font-weight:bold; padding:4px 0; }}
QLabel#sidebarDate {{ font-size:13px; color:{C["text_secondary"]}; padding:2px 0; }}

/* ══ Input ══ */
QLineEdit, QTextEdit {{
    background: {C["bg_secondary"]}; color: {C["text_primary"]};
    border:1px solid {C["border"]}; border-radius:6px; padding:8px; font-size:13px;
    selection-background-color: {C["accent"]};
}}
QLineEdit:focus, QTextEdit:focus {{ border-color: {C["accent"]}; }}

/* ══ ComboBox ══ */
QComboBox {{
    background: {C["bg_secondary"]}; color: {C["text_primary"]};
    border:1px solid {C["border"]}; border-radius:6px; padding:6px 12px; font-size:13px;
}}
QComboBox:hover {{ border-color: {C["accent"]}; }}
QComboBox::drop-down {{ border:none; width:24px; }}
QComboBox QAbstractItemView {{
    background: {C["bg_secondary"]}; color: {C["text_primary"]};
    border:1px solid {C["border"]}; selection-background-color: {C["bg_selected"]};
}}

/* ══ CheckBox ══ */
QCheckBox {{ color: {C["text_primary"]}; spacing:8px; font-size:13px; }}
QCheckBox::indicator {{
    width:18px; height:18px; border-radius:4px;
    border:2px solid {C["border"]}; background: {C["bg_secondary"]};
}}
QCheckBox::indicator:checked {{ background: {C["accent"]}; border-color: {C["accent"]}; }}

/* ══ TimeEdit / DateEdit ══ */
QTimeEdit, QDateEdit {{
    background: {C["bg_secondary"]}; color: {C["text_primary"]};
    border:1px solid {C["border"]}; border-radius:6px; padding:6px 12px; font-size:13px;
}}
QTimeEdit:focus, QDateEdit:focus {{ border-color: {C["accent"]}; }}

/* ══ Dialog ══ */
QDialog {{ background: {C["bg_primary"]}; }}

/* ══ Frame ══ */
QFrame#sidebar {{
    background: {C["bg_secondary"]};
    border-left:1px solid {C["border"]}; border-radius:0;
}}
QFrame#eventCard {{
    background: {C["bg_tertiary"]}; border-radius:8px;
    border:1px solid {C["border"]};
}}
QFrame#eventCard:hover {{ border-color: {C["accent"]}; background: {C["bg_hover"]}; }}

/* ══ StatusBar ══ */
QStatusBar {{
    background: {C["bg_secondary"]}; color: {C["text_secondary"]};
    border-top:1px solid {C["border"]}; font-size:12px; padding:4px 12px;
}}

/* ══ ToolTip ══ */
QToolTip {{
    background: {C["bg_tertiary"]}; color: {C["text_primary"]};
    border:1px solid {C["border"]}; border-radius:4px; padding:6px; font-size:12px;
}}

/* ══ Menu ══ */
QMenu {{
    background: {C["bg_secondary"]}; color: {C["text_primary"]};
    border:1px solid {C["border"]}; border-radius:8px; padding:4px;
}}
QMenu::item {{ padding:8px 24px; border-radius:4px; }}
QMenu::item:selected {{ background: {C["bg_selected"]}; }}

/* ══ ScrollArea ══ */
QScrollArea {{ border:none; background:transparent; }}
"""
