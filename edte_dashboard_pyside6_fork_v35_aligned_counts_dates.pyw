from __future__ import annotations

import ctypes
import json
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QDate, QEvent, QObject, QPoint, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QAction, QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QDateEdit,
    QScrollArea,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

API_BASE = "https://api.smartsheet.com/2.0"

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

SHEET_DEFINITIONS = {
    "embroidery": {
        "sheet_id": 6687190416680836,
        "name": "Embroidery Sew Out Request",
        "date_filter_columns": ["Completed Date"],
        "count_columns": ["ID"],
        "metric_columns": [
            "Time From Submit to Complete (Hours)",
            "Time from Submit to complete (Hours)",
        ],
        "kpi_title": "Sew Out SLA",
        "kpi_subtitle": "Goal: 24 hrs",
        "count_title": "Embroidery Sew Out Requests",
    },
    "wash": {
        "sheet_id": 8594546254368644,
        "name": "2024 Wash Grid",
        "date_filter_columns": ["CompleteTime"],
        "count_columns": ["ID"],
        "metric_columns": ["Total Time (KPI): Hours"],
        "kpi_title": "Wash SLA",
        "kpi_subtitle": 'Goal: 1.75 hrs',
        "count_title": "Wash Completed",
    },
    "heat_transfer": {
        "sheet_id": 1328659157018500,
        "name": "Heat Transfer",
        "date_filter_columns": ["Completion"],
        "count_columns": ["Decoration Type"],
        "metric_columns": ["SLA"],
        "kpi_title": "Inbound Trim SLA",
        "kpi_subtitle": 'Goal: 48 hrs',
        "count_title": "Heat Transfer Completed",
    },
    "sample_production": {
        "sheet_id": 8319092999382916,
        "name": "SampleProductionTracker",
        "date_filter_columns": ["MFG Due Date"],
        "count_columns": ["MFG Completion Date"],
        "completion_date_columns": ["MFG Completion Date"],
        "due_date_columns": ["MFG Due Date"],
        "kpi_title": "Sample SLA",
        "kpi_subtitle": 'Goal: MFG Due Date',
        "count_title": "Samples Completed",
    },
    "rnd": {
        "sheet_id": 3736473288632196,
        "name": "R&D Requests",
        "date_filter_columns": ["Completed Date"],
        "completed_date_columns": ["Completed Date"],
        "status_columns": ["Status"],
        "title_columns": ["Title"],
        "lead_columns": ["Lead"],
        "count_title": "R&D Completed",
    },
}

MONTHS = [
    ("Jan", 1), ("Feb", 2), ("Mar", 3), ("Apr", 4), ("May", 5), ("Jun", 6),
    ("Jul", 7), ("Aug", 8), ("Sep", 9), ("Oct", 10), ("Nov", 11), ("Dec", 12)
]

PALETTE = {
    "bg": "#071427",
    "surface": "#0A1A31",
    "surface_2": "#0D213D",
    "card": "#0B1C36",
    "border": "#1E314D",
    "text": "#F4F7FB",
    "muted": "#AAB6CC",
    "purple": "#8B5CF6",
    "purple_2": "#A855F7",
    "gold": "#F4C95D",
    "chip_bg": "#1c2133",
    "chip_border": "#524520",
}

STATUS_ORDER = {
    "inprogress": 0,
    "staged": 1,
    "submitted,waitingonreview": 2,
    "holdofissues": 3,
    "holdforproduct": 4,
    "hold": 5,
}

EXCLUDED_STATUSES = {
    "complete,awaitingvalidation",
    "complete",
    "completed",
    "cancelled/rejected",
    "canceled/rejected",
    "cancelledorrejected",
    "canceledorrejected",
    "agedout",
    "pass",
}


def parse_date(value: Any) -> datetime | None:
    if value in (None, "", False):
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, (int, float)):
        if value > 20000:
            try:
                return datetime(1899, 12, 30) + timedelta(days=float(value))
            except Exception:
                return None
        return None

    text = str(value).strip()
    if not text:
        return None

    normalized = text.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized).replace(tzinfo=None)
    except ValueError:
        pass

    candidates = [
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %I:%M:%S %p",
        "%Y-%m-%d %I:%M %p",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%m/%d/%Y",
        "%m/%d/%y",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%m/%d/%Y %I:%M:%S %p",
        "%m/%d/%Y %I:%M %p",
        "%m/%d/%y %H:%M:%S",
        "%m/%d/%y %H:%M",
        "%m/%d/%y %I:%M:%S %p",
        "%m/%d/%y %I:%M %p",
        "%Y/%m/%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d %I:%M:%S %p",
        "%Y/%m/%d %I:%M %p",
    ]
    for fmt in candidates:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_number(value: Any) -> float | None:
    if value in (None, "", False):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def row_to_dict(columns: list[dict[str, Any]], row: dict[str, Any]) -> dict[str, Any]:
    id_to_title = {col["id"]: col.get("title", f"Column {col['id']}") for col in columns}
    row_dict: dict[str, Any] = {}
    for cell in row.get("cells", []):
        title = id_to_title.get(cell.get("columnId"))
        if not title:
            continue
        row_dict[title] = cell.get("value")
        row_dict[f"{title}__display"] = cell.get("displayValue")
    return row_dict


def get_first_value(row_dict: dict[str, Any], columns: list[str]) -> Any:
    for column in columns:
        value = row_dict.get(column)
        display = row_dict.get(f"{column}__display")
        if value not in (None, "", False):
            return value
        if display not in (None, "", False):
            return display
    return None


def normalize_status(value: Any) -> str:
    if value in (None, "", False):
        return ""
    return str(value).strip().lower().replace(" ", "")


def row_in_date_range(row_dict: dict[str, Any], date_columns: list[str], start_date, end_date) -> bool:
    dt = parse_date(get_first_value(row_dict, date_columns))
    if not dt:
        return False
    row_date = dt.date()
    return start_date <= row_date <= end_date


class SmartsheetClient:
    def __init__(self, token: str):
        self.token = token.strip()

    def _request_json(self, url: str) -> dict[str, Any]:
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=90) as response:
            return json.loads(response.read().decode("utf-8"))

    def fetch_sheet_rows(self, sheet_id: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        params = urllib.parse.urlencode({"level": 2})
        url = f"{API_BASE}/sheets/{sheet_id}?{params}"
        data = self._request_json(url)
        return data.get("columns", []), data.get("rows", [])


class FetchSignals(QObject):
    finished = Signal(dict, list)
    failed = Signal(str)


class FetchWorker(QRunnable):
    def __init__(self, client: SmartsheetClient, start_date, end_date):
        super().__init__()
        self.client = client
        self.start_date = start_date
        self.end_date = end_date
        self.signals = FetchSignals()

    def run(self) -> None:
        try:
            results: dict[str, list[dict[str, Any]]] = {}
            errors: list[str] = []
            for key, definition in SHEET_DEFINITIONS.items():
                try:
                    columns, rows = self.client.fetch_sheet_rows(definition["sheet_id"])
                    results[key] = [row_to_dict(columns, row) for row in rows]
                except urllib.error.HTTPError as exc:
                    body = exc.read().decode("utf-8", errors="ignore")
                    results[key] = []
                    errors.append(f'{definition["name"]}: HTTP {exc.code} - {body or exc.reason}')
                except urllib.error.URLError as exc:
                    results[key] = []
                    errors.append(f'{definition["name"]}: Network error - {exc.reason}')
                except Exception as exc:  # noqa: BLE001
                    results[key] = []
                    errors.append(f'{definition["name"]}: {exc}')

            processed = process_results(results, self.start_date, self.end_date)
            self.signals.finished.emit(processed, errors)
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(str(exc))


@dataclass
class OpenProject:
    title: str
    lead: str
    status: str


class OpenProjectsModel(QAbstractTableModel):
    headers = ["Title", "Lead", "Status"]

    def __init__(self, rows: list[OpenProject] | None = None):
        super().__init__()
        self.rows = rows or []

    def set_rows(self, rows: list[OpenProject]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=None):  # noqa: N802
        return 0 if parent and parent.isValid() else len(self.rows)

    def columnCount(self, parent=None):  # noqa: N802
        return 0 if parent and parent.isValid() else 3

    def data(self, index, role=Qt.DisplayRole):  # noqa: N802
        if not index.isValid() or not (0 <= index.row() < len(self.rows)):
            return None
        row = self.rows[index.row()]
        if role == Qt.DisplayRole:
            if index.column() == 0:
                return row.title
            if index.column() == 1:
                return row.lead
            if index.column() == 2:
                return row.status
        if role == Qt.ForegroundRole:
            return QColor(PALETTE["text"])
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):  # noqa: N802
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self.headers[section]
        return None


def process_results(results: dict[str, list[dict[str, Any]]], start_date, end_date) -> dict[str, Any]:
    processed: dict[str, Any] = {"kpis": {}, "counts": {}, "open_projects": []}

    emb_rows = [r for r in results["embroidery"] if row_in_date_range(r, SHEET_DEFINITIONS["embroidery"]["date_filter_columns"], start_date, end_date)]
    emb_count = sum(1 for r in emb_rows if get_first_value(r, SHEET_DEFINITIONS["embroidery"]["count_columns"]) not in (None, "", False))
    emb_den = 0
    emb_num = 0
    for r in emb_rows:
        metric = parse_number(get_first_value(r, SHEET_DEFINITIONS["embroidery"]["metric_columns"]))
        if metric is None:
            continue
        emb_den += 1
        if metric <= 24:
            emb_num += 1
    processed["counts"]["embroidery"] = emb_count
    processed["kpis"]["embroidery"] = round((emb_num / emb_den) * 100, 1) if emb_den else None

    wash_rows = [r for r in results["wash"] if row_in_date_range(r, SHEET_DEFINITIONS["wash"]["date_filter_columns"], start_date, end_date)]

    # Overall Wash completed count includes every completed wash in the selected date range,
    # including Saturday and Sunday.
    wash_count = sum(1 for r in wash_rows if get_first_value(r, SHEET_DEFINITIONS["wash"]["count_columns"]) not in (None, "", False))

    # Wash KPI excludes Saturday and Sunday from both numerator and denominator.
    wash_den = 0
    wash_num = 0
    for r in wash_rows:
        count_val = get_first_value(r, SHEET_DEFINITIONS["wash"]["count_columns"])
        if count_val in (None, "", False):
            continue

        complete_dt = parse_date(get_first_value(r, SHEET_DEFINITIONS["wash"]["date_filter_columns"]))
        if complete_dt is None or complete_dt.weekday() >= 5:
            # Python weekday(): Monday=0 through Friday=4, Saturday=5, Sunday=6
            continue

        wash_den += 1
        metric = parse_number(get_first_value(r, SHEET_DEFINITIONS["wash"]["metric_columns"]))
        if metric is not None and metric <= 2:
            wash_num += 1

    processed["counts"]["wash"] = wash_count
    processed["kpis"]["wash"] = round((wash_num / wash_den) * 100, 1) if wash_den else None

    ht_rows = [r for r in results["heat_transfer"] if row_in_date_range(r, SHEET_DEFINITIONS["heat_transfer"]["date_filter_columns"], start_date, end_date)]
    ht_count = sum(1 for r in ht_rows if get_first_value(r, SHEET_DEFINITIONS["heat_transfer"]["count_columns"]) not in (None, "", False))
    ht_den = ht_count
    ht_num = 0
    for r in ht_rows:
        count_val = get_first_value(r, SHEET_DEFINITIONS["heat_transfer"]["count_columns"])
        metric = parse_number(get_first_value(r, SHEET_DEFINITIONS["heat_transfer"]["metric_columns"]))
        if count_val in (None, "", False):
            continue
        if metric is not None and metric <= 2:
            ht_num += 1
    processed["counts"]["heat_transfer"] = ht_count
    processed["kpis"]["heat_transfer"] = round((ht_num / ht_den) * 100, 1) if ht_den else None

    s_rows = [r for r in results["sample_production"] if row_in_date_range(r, SHEET_DEFINITIONS["sample_production"]["date_filter_columns"], start_date, end_date)]
    s_count = sum(1 for r in s_rows if get_first_value(r, SHEET_DEFINITIONS["sample_production"]["count_columns"]) not in (None, "", False))
    s_den = 0
    s_num = 0
    for r in s_rows:
        completion_dt = parse_date(get_first_value(r, SHEET_DEFINITIONS["sample_production"]["completion_date_columns"]))
        due_dt = parse_date(get_first_value(r, SHEET_DEFINITIONS["sample_production"]["due_date_columns"]))
        if completion_dt is None:
            continue
        s_den += 1
        if due_dt is not None and (completion_dt.date() - due_dt.date()).days <= 0:
            s_num += 1
    processed["counts"]["sample_production"] = s_count
    processed["kpis"]["sample_production"] = round((s_num / s_den) * 100, 1) if s_den else None

    rnd_rows = [r for r in results["rnd"] if row_in_date_range(r, SHEET_DEFINITIONS["rnd"]["date_filter_columns"], start_date, end_date)]
    rnd_completed = sum(1 for r in rnd_rows if get_first_value(r, SHEET_DEFINITIONS["rnd"]["completed_date_columns"]) not in (None, "", False))
    processed["counts"]["rnd"] = rnd_completed

    open_projects: list[OpenProject] = []
    for r in results["rnd"]:
        completed = get_first_value(r, SHEET_DEFINITIONS["rnd"]["completed_date_columns"])
        status = normalize_status(get_first_value(r, SHEET_DEFINITIONS["rnd"]["status_columns"]))
        if completed not in (None, "", False):
            continue
        if status in EXCLUDED_STATUSES:
            continue
        title = str(get_first_value(r, SHEET_DEFINITIONS["rnd"]["title_columns"]) or "(Untitled)")
        lead = str(get_first_value(r, SHEET_DEFINITIONS["rnd"]["lead_columns"]) or "—")
        raw_status = str(get_first_value(r, SHEET_DEFINITIONS["rnd"]["status_columns"]) or "—")
        open_projects.append(OpenProject(title=title, lead=lead, status=raw_status))

    open_projects.sort(key=lambda x: (STATUS_ORDER.get(normalize_status(x.status), 999), normalize_status(x.status), x.title.lower()))
    processed["open_projects"] = open_projects
    return processed


class ChipButton(QPushButton):
    def __init__(self, text: str, width: int = 58):
        super().__init__(text)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(28)
        self.setFixedWidth(width)
        self.setProperty("chip", True)


class CardFrame(QFrame):
    def __init__(self, object_name: str):
        super().__init__()
        self.setObjectName(object_name)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)


class KPIWidget(CardFrame):
    def __init__(self, title: str, subtitle: str):
        super().__init__("KpiCard")
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        self.title_label = QLabel(title)
        self.title_label.setObjectName("SectionLikeTitle")
        self.title_label.setWordWrap(True)
        top_row.addWidget(self.title_label)
        top_row.addStretch(1)
        self.kpi_chip = QLabel("KPI")
        self.kpi_chip.setObjectName("ChipLabel")
        top_row.addWidget(self.kpi_chip)
        layout.addLayout(top_row)

        layout.addStretch(1)

        self.value_label = QLabel("—")
        self.value_label.setObjectName("KpiValue")
        self.value_label.setAlignment(Qt.AlignCenter)
        self.value_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.value_label, alignment=Qt.AlignCenter)

        layout.addStretch(1)

        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setObjectName("CardSubtitle")
        self.subtitle_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.subtitle_label)

    def set_value(self, value: float | None) -> None:
        if value is None:
            self.value_label.setText("—")
            self.value_label.setStyleSheet(f"color: {PALETTE['text']};")
        else:
            self.value_label.setText(f"{value:.1f}%")
            color = PALETTE["gold"] if value >= 95 else PALETTE["purple"]
            self.value_label.setStyleSheet(f"color: {color};")

    def set_compact_mode(self, compact: bool) -> None:
        title_font = self.title_label.font()
        value_font = self.value_label.font()
        sub_font = self.subtitle_label.font()
        chip_font = self.kpi_chip.font()
        title_font.setPointSize(13 if compact else 15)
        value_font.setPointSize(30 if compact else 36)
        sub_font.setPointSize(8 if compact else 9)
        chip_font.setPointSize(7 if compact else 8)
        self.title_label.setFont(title_font)
        self.value_label.setFont(value_font)
        self.subtitle_label.setFont(sub_font)
        self.kpi_chip.setFont(chip_font)


class CountWidget(CardFrame):
    def __init__(self, title: str):
        super().__init__("CountCard")
        self.setMinimumHeight(180)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(8)

        # Fixed title area keeps all metric numbers aligned horizontally,
        # even when some card titles wrap to two lines.
        self.title_label = QLabel(title)
        self.title_label.setObjectName("CardTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setMinimumHeight(58)
        self.title_label.setMaximumHeight(58)
        self.title_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        layout.addWidget(self.title_label)

        self.value_label = QLabel("—")
        self.value_label.setObjectName("CountValue")
        self.value_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        layout.addWidget(self.value_label)

        layout.addStretch(1)

    def set_value(self, value: int) -> None:
        self.value_label.setText(f"{value:,}")

    def set_compact_mode(self, compact: bool) -> None:
        title_font = self.title_label.font()
        value_font = self.value_label.font()
        title_font.setPointSize(12 if compact else 15)
        value_font.setPointSize(30 if compact else 36)
        self.title_label.setFont(title_font)
        self.value_label.setFont(value_font)
        self.title_label.setMinimumHeight(52 if compact else 58)
        self.title_label.setMaximumHeight(52 if compact else 58)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("EDTE KPI Dashboard (PySide6 Fork)")
        self.resize(1600, 980)
        self.setMinimumSize(1280, 820)
        self._keep_awake_enabled = False
        self.enable_keep_awake()

        today = datetime.now().date()
        first_of_month = today.replace(day=1)
        if today.month == 12:
            first_of_next_month = today.replace(year=today.year + 1, month=1, day=1)
        else:
            first_of_next_month = today.replace(month=today.month + 1, day=1)
        last_of_month = first_of_next_month - timedelta(days=1)
        self.selected_start_date = first_of_month
        self.selected_end_date = last_of_month

        self.thread_pool = QThreadPool.globalInstance()
        self.open_projects_model = OpenProjectsModel()

        self.config_data = self.load_config()
        self.client = SmartsheetClient(self.config_data["api_token"])

        self.kpi_widgets: dict[str, KPIWidget] = {}
        self.count_widgets: dict[str, CountWidget] = {}

        self.setStyleSheet(self.stylesheet())
        self.build_ui()
        self.apply_responsive_layout()

        toggle_fs = QAction(self)
        toggle_fs.setShortcut("F11")
        toggle_fs.triggered.connect(self.toggle_fullscreen)
        self.addAction(toggle_fs)

        exit_fs = QAction(self)
        exit_fs.setShortcut("Esc")
        exit_fs.triggered.connect(self.exit_fullscreen)
        self.addAction(exit_fs)

        self.showFullScreen()
        self.set_loading(True, "Loading data...")
        self.refresh_data()

    def closeEvent(self, event):  # noqa: N802
        self.disable_keep_awake()
        super().closeEvent(event)

    def enable_keep_awake(self) -> None:
        if hasattr(ctypes, "windll") and hasattr(ctypes.windll, "kernel32"):
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(
                    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                )
                self._keep_awake_enabled = True
            except Exception:
                self._keep_awake_enabled = False

    def disable_keep_awake(self) -> None:
        if self._keep_awake_enabled and hasattr(ctypes, "windll") and hasattr(ctypes.windll, "kernel32"):
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
            except Exception:
                pass

    def load_config(self) -> dict[str, str]:
        config_path = Path(__file__).resolve().parent / "config.json"
        if not config_path.exists():
            QMessageBox.critical(self, "Missing config.json", "Create config.json in the same folder as this script.")
            raise SystemExit(1)
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        token = str(config.get("api_token", "")).strip()
        if not token:
            QMessageBox.critical(self, "Missing API Token", "config.json must contain api_token.")
            raise SystemExit(1)
        return config

    def stylesheet(self) -> str:
        return f"""
        QMainWindow, QWidget#RootContent {{
            background: {PALETTE['bg']};
        }}
        QWidget {{
            color: {PALETTE['text']};
            font-family: Segoe UI, Arial, sans-serif;
            font-size: 10pt;
        }}
        QLabel {{
            background: transparent;
        }}
        QLabel#Eyebrow {{
            color: #BFA9FF;
            font-size: 9pt;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        QLabel#PageTitle {{
            color: {PALETTE['text']};
            font-size: 22pt;
            font-weight: 700;
        }}
        QLabel#Muted {{
            color: {PALETTE['muted']};
        }}
        QFrame#HeaderCard, QFrame#SectionCard, QFrame#KpiCard, QFrame#CountCard {{
            background: {PALETTE['surface']};
            border: 1px solid {PALETTE['border']};
            border-radius: 28px;
        }}
        QFrame#KpiCard {{
            background: {PALETTE['card']};
        }}
        QFrame#CountCard {{
            background: {PALETTE['card']};
            border-radius: 24px;
        }}
        QLabel#SectionTitle, QLabel#SectionLikeTitle {{
            color: {PALETTE['text']};
            font-size: 15pt;
            font-weight: 700;
        }}
        QLabel#CardTitle {{
            color: {PALETTE['text']};
            font-size: 14pt;
            font-weight: 700;
        }}
        QLabel#CardSubtitle {{
            color: {PALETTE['muted']};
            font-size: 9pt;
        }}
        QLabel#KpiValue {{
            font-size: 36pt;
            font-weight: 700;
        }}
        QLabel#CountValue {{
            color: {PALETTE['text']};
            font-size: 36pt;
            font-weight: 700;
        }}
        QPushButton#RefreshLink {{
            background: transparent;
            border: none;
            color: {PALETTE['purple']};
            padding: 0px;
            margin: 0px;
            text-align: left;
            font-size: 9pt;
            font-weight: 700;
        }}
        QPushButton#RefreshLink:hover {{
            color: {PALETTE['purple_2']};
            text-decoration: underline;
        }}
        QLabel#ChipLabel {{
            background: {PALETTE['chip_bg']};
            color: {PALETTE['gold']};
            border: 1px solid {PALETTE['chip_border']};
            border-radius: 14px;
            padding: 6px 10px;
            font-size: 8pt;
            font-weight: 700;
        }}
        QPushButton#RefreshButton {{
            background: {PALETTE['purple']};
            color: white;
            border: 1px solid {PALETTE['purple']};
            border-radius: 18px;
            padding: 10px 16px;
            font-weight: 700;
        }}
        QPushButton#RefreshButton:hover {{
            background: {PALETTE['purple_2']};
        }}
        QPushButton[chip="true"] {{
            background: {PALETTE['surface_2']};
            border: 1px solid {PALETTE['border']};
            border-radius: 14px;
            color: {PALETTE['text']};
            padding: 6px 8px;
            font-size: 8pt;
        }}
        QPushButton[chip="true"]:checked {{
            background: {PALETTE['purple']};
            border: 1px solid {PALETTE['purple']};
            color: white;
        }}
        QPushButton[chip="true"]:hover {{
            background: #183152;
        }}
        QTableView {{
            background: {PALETTE['surface_2']};
            border: 1px solid {PALETTE['border']};
            border-radius: 16px;
            gridline-color: {PALETTE['border']};
            selection-background-color: #16345C;
            selection-color: {PALETTE['text']};
        }}
        QHeaderView::section {{
            background: #102540;
            color: {PALETTE['muted']};
            border: none;
            border-right: 1px solid {PALETTE['border']};
            padding: 8px;
            font-weight: 700;
        }}
        QScrollArea {{ border: none; }}
        QScrollBar:vertical {{
            background: {PALETTE['bg']};
            width: 12px;
            margin: 4px;
        }}
        QScrollBar::handle:vertical {{
            background: {PALETTE['border']};
            min-height: 30px;
            border-radius: 6px;
        }}
        """

    def build_ui(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.setCentralWidget(scroll)

        content = QWidget()
        content.setObjectName("RootContent")
        scroll.setWidget(content)
        root = QVBoxLayout(content)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(16)

        header = CardFrame("HeaderCard")
        header.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(0)

        accent = QFrame()
        accent.setFixedHeight(4)
        accent.setStyleSheet(f"background: {PALETTE['purple']}; border: none; border-top-left-radius: 28px; border-top-right-radius: 28px;")
        header_layout.addWidget(accent)

        header_body = QWidget()
        header_body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        hb = QBoxLayout(QBoxLayout.LeftToRight, header_body)
        hb.setContentsMargins(18, 18, 18, 18)
        hb.setSpacing(24)
        hb.setAlignment(Qt.AlignTop)
        header_layout.addWidget(header_body)

        left_col = QVBoxLayout()
        left_col.setSpacing(8)
        self.header_split = hb
        hb.addLayout(left_col, 5)

        eyebrow = QLabel("INTERNAL OPERATIONS DASHBOARD")
        eyebrow.setObjectName("Eyebrow")
        left_col.addWidget(eyebrow, alignment=Qt.AlignLeft)

        page_title = QLabel("EDTE KPI Dashboard")
        page_title.setObjectName("PageTitle")
        left_col.addWidget(page_title, alignment=Qt.AlignLeft)

        subtitle = QLabel("MFG Focused KPI + Open Projects")
        subtitle.setObjectName("Muted")
        left_col.addWidget(subtitle, alignment=Qt.AlignLeft)

        date_label = QLabel("Date Range")
        date_label.setObjectName("Muted")
        date_label.setStyleSheet(f"font-weight: 700; color: {PALETTE['muted']};")
        left_col.addWidget(date_label, alignment=Qt.AlignLeft)

        date_row = QHBoxLayout()
        date_row.setSpacing(8)

        start_label = QLabel("Start")
        start_label.setObjectName("Muted")
        date_row.addWidget(start_label)

        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("MM-dd-yy")
        self.start_date_edit.setDate(QDate(self.selected_start_date.year, self.selected_start_date.month, self.selected_start_date.day))
        self.start_date_edit.dateChanged.connect(self.on_date_range_changed)
        self.start_date_edit.setMinimumWidth(128)
        self.start_date_edit.setMinimumHeight(34)
        self.start_date_edit.setStyleSheet(
            f"background: {PALETTE['surface_2']}; border: 1px solid {PALETTE['border']}; "
            f"border-radius: 14px; padding: 6px 12px; color: {PALETTE['text']};"
        )
        date_row.addWidget(self.start_date_edit)

        end_label = QLabel("End")
        end_label.setObjectName("Muted")
        date_row.addWidget(end_label)

        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("MM-dd-yy")
        self.end_date_edit.setDate(QDate(self.selected_end_date.year, self.selected_end_date.month, self.selected_end_date.day))
        self.end_date_edit.dateChanged.connect(self.on_date_range_changed)
        self.end_date_edit.setMinimumWidth(128)
        self.end_date_edit.setMinimumHeight(34)
        self.end_date_edit.setStyleSheet(
            f"background: {PALETTE['surface_2']}; border: 1px solid {PALETTE['border']}; "
            f"border-radius: 14px; padding: 6px 12px; color: {PALETTE['text']};"
        )
        date_row.addWidget(self.end_date_edit)
        date_row.addStretch(1)

        date_wrapper = QWidget()
        date_wrapper.setLayout(date_row)
        left_col.addWidget(date_wrapper)

        self.refresh_button = QPushButton("Refresh Data")
        self.refresh_button.setObjectName("RefreshLink")
        self.refresh_button.clicked.connect(self.refresh_data)
        self.refresh_button.setCursor(Qt.PointingHandCursor)
        self.refresh_button.setFlat(True)
        left_col.addWidget(self.refresh_button, alignment=Qt.AlignLeft)

        self.loading_label = QLabel("Loading data...")
        self.loading_label.setStyleSheet(f"color: {PALETTE['gold']}; font-weight: 700;")
        left_col.addWidget(self.loading_label, alignment=Qt.AlignLeft)


        right_col = QVBoxLayout()
        right_col.setSpacing(12)
        hb.addLayout(right_col, 7)

        self.last_refresh_label = QLabel("Not refreshed yet")
        self.last_refresh_label.setObjectName("Muted")
        self.last_refresh_label.setAlignment(Qt.AlignRight | Qt.AlignTop)
        right_col.addWidget(self.last_refresh_label, alignment=Qt.AlignRight)


        counts_row_host = QWidget()
        counts_row = QBoxLayout(QBoxLayout.LeftToRight, counts_row_host)
        self.header_counts_layout = counts_row
        counts_row.setContentsMargins(0, 0, 0, 0)
        counts_row.setSpacing(12)

        self.count_widgets["embroidery"] = CountWidget("Embroidery\nSew Outs")
        self.count_widgets["heat_transfer"] = CountWidget("Heat\nTransfer")
        self.count_widgets["wash"] = CountWidget("MFG Wash")
        self.count_widgets["sample_production"] = CountWidget("Samples")
        self.count_widgets["rnd"] = CountWidget("R&D\nProjects")

        for key in ["embroidery", "heat_transfer", "wash", "sample_production", "rnd"]:
            counts_row.addWidget(self.count_widgets[key], 1)

        right_col.addWidget(counts_row_host)

        root.addWidget(header, 0)

        body = QBoxLayout(QBoxLayout.LeftToRight)
        self.body_layout = body
        body.setSpacing(16)
        root.addLayout(body, 1)

        left_body = QVBoxLayout()
        left_body.setSpacing(14)
        body.addLayout(left_body, 2)

        right_body = QVBoxLayout()
        right_body.setSpacing(0)
        body.addLayout(right_body, 1)

        kpi_grid_host = QWidget()
        self.kpi_grid_host = kpi_grid_host
        kpi_grid = QGridLayout(kpi_grid_host)
        kpi_grid.setContentsMargins(0, 0, 0, 0)
        kpi_grid.setHorizontalSpacing(10)
        self.kpi_grid = kpi_grid
        kpi_grid.setVerticalSpacing(12)

        self.kpi_widgets["embroidery"] = KPIWidget(SHEET_DEFINITIONS["embroidery"]["kpi_title"], SHEET_DEFINITIONS["embroidery"]["kpi_subtitle"])
        self.kpi_widgets["wash"] = KPIWidget(SHEET_DEFINITIONS["wash"]["kpi_title"], SHEET_DEFINITIONS["wash"]["kpi_subtitle"])
        self.kpi_widgets["heat_transfer"] = KPIWidget(SHEET_DEFINITIONS["heat_transfer"]["kpi_title"], SHEET_DEFINITIONS["heat_transfer"]["kpi_subtitle"])
        self.kpi_widgets["sample_production"] = KPIWidget(SHEET_DEFINITIONS["sample_production"]["kpi_title"], SHEET_DEFINITIONS["sample_production"]["kpi_subtitle"])

        kpi_grid.addWidget(self.kpi_widgets["embroidery"], 0, 0)
        kpi_grid.addWidget(self.kpi_widgets["wash"], 0, 1)
        kpi_grid.addWidget(self.kpi_widgets["heat_transfer"], 1, 0)
        kpi_grid.addWidget(self.kpi_widgets["sample_production"], 1, 1)

        left_body.addWidget(kpi_grid_host, 1)

        self.open_section = CardFrame("SectionCard")
        open_section = self.open_section
        open_layout = QVBoxLayout(open_section)
        open_layout.setContentsMargins(18, 18, 18, 18)
        open_layout.setSpacing(12)

        open_header = QHBoxLayout()
        open_title_stack = QVBoxLayout()
        open_title = QLabel("Open R&D Projects")
        open_title.setObjectName("SectionTitle")
        open_title_stack.addWidget(open_title)
        open_sub = QLabel("")
        open_sub.setObjectName("Muted")
        open_title_stack.addWidget(open_sub)
        open_header.addLayout(open_title_stack)
        open_header.addStretch(1)
        open_chip = QLabel("Not affected by Date Range filter")
        open_chip.setObjectName("ChipLabel")
        open_header.addWidget(open_chip)
        open_layout.addLayout(open_header)

        self.open_count_label = QLabel("0 projects currently open")
        self.open_count_label.setObjectName("Muted")
        open_layout.addWidget(self.open_count_label)

        self.open_table = QTableView()
        self.open_table.setModel(self.open_projects_model)
        self.open_table.setAlternatingRowColors(False)
        self.open_table.setSelectionBehavior(QTableView.SelectRows)
        self.open_table.setSelectionMode(QTableView.SingleSelection)
        self.open_table.setEditTriggers(QTableView.NoEditTriggers)
        self.open_table.verticalHeader().setVisible(False)
        self.open_table.horizontalHeader().setStretchLastSection(False)
        self.open_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.open_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.open_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        open_layout.addWidget(self.open_table, 1)
        right_body.addWidget(open_section, 1)

        footer = QLabel("Loading data...")
        footer.setObjectName("Muted")
        footer.setProperty("footerStatus", True)
        footer.setWordWrap(True)
        self.footer_status = footer
        root.addWidget(footer)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.apply_responsive_layout()

    def apply_responsive_layout(self) -> None:
        width = self.width()
        compact = width < 1500
        stacked = width < 1380
        header_stacked = width < 1650

        if hasattr(self, "header_split"):
            self.header_split.setDirection(QBoxLayout.TopToBottom if header_stacked else QBoxLayout.LeftToRight)
            self.header_split.setSpacing(18 if compact else 24)

        if hasattr(self, "header_counts_layout"):
            self.header_counts_layout.setSpacing(8 if compact else 12)

        if hasattr(self, "body_layout"):
            self.body_layout.setDirection(QBoxLayout.TopToBottom if stacked else QBoxLayout.LeftToRight)
            self.body_layout.setSpacing(12 if compact else 16)

        if hasattr(self, "kpi_grid"):
            if stacked:
                # 1 column when screen is narrower
                widgets = [
                    self.kpi_widgets["embroidery"],
                    self.kpi_widgets["wash"],
                    self.kpi_widgets["heat_transfer"],
                    self.kpi_widgets["sample_production"],
                ]
                for i in reversed(range(self.kpi_grid.count())):
                    self.kpi_grid.itemAt(i).widget().setParent(None)
                for row, widget in enumerate(widgets):
                    self.kpi_grid.addWidget(widget, row, 0)
                self.kpi_grid.setHorizontalSpacing(0)
            else:
                widgets = [
                    self.kpi_widgets["embroidery"],
                    self.kpi_widgets["wash"],
                    self.kpi_widgets["heat_transfer"],
                    self.kpi_widgets["sample_production"],
                ]
                for i in reversed(range(self.kpi_grid.count())):
                    self.kpi_grid.itemAt(i).widget().setParent(None)
                self.kpi_grid.addWidget(widgets[0], 0, 0)
                self.kpi_grid.addWidget(widgets[1], 0, 1)
                self.kpi_grid.addWidget(widgets[2], 1, 0)
                self.kpi_grid.addWidget(widgets[3], 1, 1)
                self.kpi_grid.setHorizontalSpacing(10 if compact else 12)

            self.kpi_grid.setVerticalSpacing(10 if compact else 12)

        for widget in self.kpi_widgets.values():
            widget.set_compact_mode(compact)
        for widget in self.count_widgets.values():
            widget.set_compact_mode(compact)

        page_title = self.findChild(QLabel, "PageTitle")
        if page_title is not None:
            font = page_title.font()
            font.setPointSize(20 if compact else 22)
            page_title.setFont(font)

    def qdate_to_date(self, qdate: QDate):
        return datetime(qdate.year(), qdate.month(), qdate.day()).date()

    def on_date_range_changed(self) -> None:
        self.selected_start_date = self.qdate_to_date(self.start_date_edit.date())
        self.selected_end_date = self.qdate_to_date(self.end_date_edit.date())

        if self.selected_start_date > self.selected_end_date:
            # Keep the range valid and inclusive
            self.selected_end_date = self.selected_start_date
            self.end_date_edit.blockSignals(True)
            self.end_date_edit.setDate(QDate(self.selected_end_date.year, self.selected_end_date.month, self.selected_end_date.day))
            self.end_date_edit.blockSignals(False)

        self.update_active_view()

    def update_active_view(self) -> None:
        return

    def set_loading(self, is_loading: bool, message: str = "") -> None:
        self.refresh_button.setEnabled(not is_loading)
        self.loading_label.setText(message if is_loading else "")
        if message:
            self.footer_status.setText(message)

    def refresh_data(self) -> None:
        self.selected_start_date = self.qdate_to_date(self.start_date_edit.date())
        self.selected_end_date = self.qdate_to_date(self.end_date_edit.date())

        if self.selected_start_date > self.selected_end_date:
            QMessageBox.warning(self, "Invalid date range", "Start Date must be on or before End Date.")
            return

        self.set_loading(True, "Loading data...")
        worker = FetchWorker(self.client, self.selected_start_date, self.selected_end_date)
        worker.signals.finished.connect(self.apply_results)
        worker.signals.failed.connect(self.handle_error)
        self.thread_pool.start(worker)

    def apply_results(self, processed: dict[str, Any], errors: list[str]) -> None:
        for key, widget in self.kpi_widgets.items():
            widget.set_value(processed["kpis"].get(key))
        for key, widget in self.count_widgets.items():
            widget.set_value(processed["counts"].get(key, 0))
        open_projects: list[OpenProject] = processed.get("open_projects", [])
        self.open_projects_model.set_rows(open_projects)
        self.open_count_label.setText(f"{len(open_projects)} projects currently open")
        self.last_refresh_label.setText(datetime.now().strftime("Last Refresh  %b %d, %Y  %I:%M %p"))
        if errors:
            self.set_loading(False, "Refresh completed with some sheet errors.")
            QMessageBox.warning(self, "Some sheets could not be loaded", "The dashboard loaded what it could.\n\n" + "\n".join(errors))
        else:
            self.set_loading(False, "Dashboard refreshed successfully.")

    def handle_error(self, message: str) -> None:
        self.set_loading(False, "Refresh failed.")
        QMessageBox.critical(self, "Refresh Error", message)

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def exit_fullscreen(self) -> None:
        self.showNormal()
        self.resize(1600, 980)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("EDTE KPI Dashboard (PySide6 Fork)")
    font = QFont("Segoe UI", 10)
    app.setFont(font)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
