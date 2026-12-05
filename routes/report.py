from flask import Blueprint, request, send_file
from database.db import get_db
from vision.calibration import is_calibrated, load_config

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    HRFlowable,
)

from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

import io
import os
import tempfile
from datetime import datetime

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

VALID_COLOR = "#1abc9c"
REJECT_COLOR = "#FF5A2A"
INVALID_COLOR = "#8E9AAF"

report_bp = Blueprint("report", __name__)

PRIMARY = colors.HexColor("#061826")
ACCENT = colors.HexColor("#E94E2E")
LIGHT_BG = colors.HexColor("#F4F6F7")
TEXT = colors.HexColor("#1F2933")
GREEN = colors.HexColor("#1abc9c")
ORANGE = colors.HexColor("#ffaf32")
GRAY = colors.HexColor("#8E9AAF")
WHITE = colors.white


class DashboardCanvas(canvas.Canvas):
    def __init__(self, *args, report_date=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.report_date = report_date
        self.pages = []

    def showPage(self):
        self.pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self.pages)
        for page_num, state in enumerate(self.pages, start=1):
            self.__dict__.update(state)
            self.draw_layout(page_num, total_pages)
            super().showPage()
        super().save()

    def draw_layout(self, page_num, total_pages):
        W, H = A4

        self.setFillColor(PRIMARY)
        self.rect(0, H - 75, W, 75, fill=1, stroke=0)

        self.setFillColor(ACCENT)
        self.rect(0, H - 80, W, 5, fill=1, stroke=0)

        self.setFillColor(WHITE)
        self.setFont("Helvetica-Bold", 20)
        self.drawString(30, H - 40, "FORCE")

        self.setFont("Helvetica-Bold", 16)
        self.drawString(120, H - 40, "Height Inspection Report")

        self.setFont("Helvetica", 9)
        self.drawString(120, H - 55, "Production Monitoring & Height Quality Dashboard")

        self.drawRightString(W - 30, H - 40, f"Date : {self.report_date}")
        self.drawRightString(W - 30, H - 55, datetime.now().strftime("%d %b %Y  %H:%M"))

        self.setFillColor(PRIMARY)
        self.rect(0, 0, W, 28, fill=1, stroke=0)

        self.setFillColor(ACCENT)
        self.rect(0, 28, W, 2, fill=1, stroke=0)

        self.setFillColor(WHITE)
        self.setFont("Helvetica", 8)
        self.drawString(25, 10, "FORCE - Height-Based Quality Control System")
        self.drawRightString(W - 25, 10, f"Page {page_num}/{total_pages}")


def create_card(title, value, color):
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "title",
        parent=styles["Normal"],
        fontSize=7,
        textColor=colors.gray,
        alignment=TA_CENTER,
    )
    value_style = ParagraphStyle(
        "value",
        parent=styles["Normal"],
        fontSize=16,
        textColor=color,
        alignment=TA_CENTER,
        leading=18,
    )

    card = Table(
        [
            [Paragraph(f"<b>{value}</b>", value_style)],
            [Paragraph(title, title_style)],
        ],
        colWidths=3.1 * cm,
        rowHeights=[0.8 * cm, 0.6 * cm],
    )
    card.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), WHITE),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#D6DBDF")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return card


def section_title(text):
    styles = getSampleStyleSheet()
    style = ParagraphStyle(
        "section",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=PRIMARY,
        spaceBefore=6,
        spaceAfter=6,
    )
    return Paragraph(f"<b>{text}</b>", style)


def make_pie(pass_count, reject_count, invalid_count, path, pass_rate):
    fig, ax = plt.subplots(figsize=(3.5, 3.5))
    values = [pass_count, reject_count, invalid_count]
    if sum(values) == 0:
        values = [1, 0, 0]

    ax.pie(
        values,
        startangle=90,
        colors=[VALID_COLOR, REJECT_COLOR, INVALID_COLOR],
        wedgeprops={"width": 0.35, "edgecolor": "white", "linewidth": 2},
    )
    ax.text(
        0,
        0,
        f"{pass_rate:.1f}%\nPass",
        ha="center",
        va="center",
        fontsize=12,
        fontweight="bold",
    )
    ax.legend(
        [
            mpatches.Patch(color=VALID_COLOR),
            mpatches.Patch(color=REJECT_COLOR),
            mpatches.Patch(color=INVALID_COLOR),
        ],
        [f"PASS ({pass_count})", f"REJECT ({reject_count})", f"INVALID ({invalid_count})"],
        loc="lower center",
        bbox_to_anchor=(0.5, -0.1),
        ncol=3,
        frameon=False,
        fontsize=7,
    )
    ax.set_title("Height Inspection Results", fontsize=11, fontweight="bold")
    plt.tight_layout()
    plt.savefig(path, dpi=300, bbox_inches="tight")
    plt.close()


def _month_label(month):
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                   "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    text = str(month)
    if len(text) >= 7 and text[4] == "-":
        try:
            return f"{month_names[int(text[5:7]) - 1]} {text[:4]}"
        except (ValueError, IndexError):
            return text
    return text


def make_bar(months, pass_data, reject_data, invalid_data, path):
    fig, ax = plt.subplots(figsize=(8, 4))
    x = range(len(months))
    width = 0.25

    series = [
        ([i - width for i in x], pass_data, "PASS", VALID_COLOR),
        (list(x), reject_data, "REJECT", REJECT_COLOR),
        ([i + width for i in x], invalid_data, "INVALID", INVALID_COLOR),
    ]

    for positions, data, label, color in series:
        bars = ax.bar(positions, data, width=width, label=label, color=color)
        for bar in bars:
            height = bar.get_height()
            if height:
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    height + 0.2,
                    str(int(height)),
                    ha="center",
                    fontsize=7,
                    fontweight="bold",
                )

    ax.set_xticks(list(x))
    ax.set_xticklabels([_month_label(month) for month in months], fontsize=8)
    ax.set_title("Monthly Height Inspection Statistics", fontsize=11, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.yaxis.grid(True, linestyle="--", alpha=0.3)
    ax.legend(fontsize=7)
    plt.tight_layout()
    plt.savefig(path, dpi=300, bbox_inches="tight")
    plt.close()


@report_bp.route("/report", methods=["GET"])
def generate_report():
    report_date = request.args.get("date", datetime.now().strftime("%Y-%m-%d"))
    db = None
    pie_path = None
    bar_path = None

    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute("""
            SELECT
                strftime('%Y-%m', created_at) as month,
                SUM(CASE WHEN status='PASS' THEN 1 ELSE 0 END) as pass_count,
                SUM(CASE WHEN status='REJECT' THEN 1 ELSE 0 END) as reject_count,
                SUM(CASE WHEN status='INVALID' THEN 1 ELSE 0 END) as invalid_count
            FROM products
            WHERE created_at >= ?
              AND status IN ('PASS','REJECT','INVALID')
            GROUP BY month
            ORDER BY month
        """, (report_date,))
        rows = cursor.fetchall()
    finally:
        if db:
            db.close()

    months = [row[0] for row in rows]
    pass_data = [row[1] or 0 for row in rows]
    reject_data = [row[2] or 0 for row in rows]
    invalid_data = [row[3] or 0 for row in rows]

    pass_count = sum(pass_data)
    reject_count = sum(reject_data)
    invalid_count = sum(invalid_data)
    total = pass_count + reject_count + invalid_count
    pass_rate = (pass_count / total * 100) if total else 0
    reject_rate = (reject_count / total * 100) if total else 0

    config = load_config()
    calibration_text = (
        f"{config['pixels_per_mm']:.4f} px/mm"
        if is_calibrated(config)
        else "NOT CALIBRATED"
    )

    tmp_dir = tempfile.gettempdir()
    pie_path = os.path.join(tmp_dir, f"force_height_pie_{os.getpid()}.png")
    bar_path = os.path.join(tmp_dir, f"force_height_bar_{os.getpid()}.png")
    make_pie(pass_count, reject_count, invalid_count, pie_path, pass_rate)
    make_bar(months, pass_data, reject_data, invalid_data, bar_path)

    buffer = io.BytesIO()
    margin = 1.2 * cm

    def canvas_factory(*args, **kwargs):
        return DashboardCanvas(*args, report_date=report_date, **kwargs)

    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=80,
        bottomMargin=35,
    )

    styles = getSampleStyleSheet()
    body_style = ParagraphStyle(
        "body",
        parent=styles["Normal"],
        fontSize=9,
        textColor=TEXT,
        leading=13,
    )

    content = []
    content.append(Paragraph(
        "<b>Production Summary Dashboard</b>",
        ParagraphStyle("title", parent=styles["Title"], fontSize=18, textColor=PRIMARY),
    ))
    content.append(Spacer(1, 0.15 * cm))
    content.append(Paragraph(
        f"""
        Height-based quality inspection statistics generated from the FORCE system.
        <br/><br/>
        <b>Start Date:</b> {report_date}<br/>
        <b>Specification:</b> {config['target_height_mm']:.2f} mm &plusmn;
        {config['tolerance_mm']:.2f} mm<br/>
        <b>Calibration:</b> {calibration_text}
        """,
        body_style,
    ))
    content.append(Spacer(1, 0.25 * cm))

    content.append(section_title("Production KPIs"))
    content.append(Table([[
        create_card("Total", total, PRIMARY),
        create_card("PASS", pass_count, GREEN),
        create_card("REJECT", reject_count, ORANGE),
        create_card("INVALID", invalid_count, GRAY),
        create_card("Pass Rate", f"{pass_rate:.1f}%", GREEN),
    ]]))
    content.append(Spacer(1, 0.2 * cm))

    content.append(section_title("Inspection Specification"))
    details = [
        ["Metric", "Value", "Status"],
        ["Total Inspected Units", str(total), "Completed"],
        ["PASS Units", str(pass_count), "PASS"],
        ["REJECT Units", str(reject_count), "REJECT"],
        ["INVALID Measurements", str(invalid_count), "INVALID"],
        ["Target Height", f"{config['target_height_mm']:.2f} mm", "SPEC"],
        ["Tolerance", f"+/- {config['tolerance_mm']:.2f} mm", "SPEC"],
        ["Pass Rate", f"{pass_rate:.1f}%", "GOOD" if pass_rate >= 90 else "REVIEW"],
        ["Reject Rate", f"{reject_rate:.1f}%", "REVIEW" if reject_rate > 10 else "GOOD"],
    ]
    table = Table(details, colWidths=[6.5 * cm, 4 * cm, 4 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5D8DC")),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    content.append(table)
    content.append(Spacer(1, 0.25 * cm))

    content.append(section_title("Visual Analysis"))
    chart_table = Table(
        [[Image(pie_path, width=180, height=180), Image(bar_path, width=240, height=170)]],
        colWidths=[8 * cm, 9 * cm],
    )
    chart_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5D8DC")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    content.append(chart_table)
    content.append(Spacer(1, 0.35 * cm))

    content.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#D6DBDF")))
    content.append(Spacer(1, 0.15 * cm))
    content.append(Paragraph(
        f"""
        <b>FORCE Production Quality Control Division</b>
        <br/><br/>
        Generated Automatically :
        {datetime.now().strftime("%d %B %Y - %H:%M")}
        """,
        body_style,
    ))

    pdf.build(content, canvasmaker=canvas_factory)

    for path in (pie_path, bar_path):
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    buffer.seek(0)
    return send_file(
        buffer,
        as_attachment=False,
        download_name=f"FORCE_Report_{report_date}.pdf",
        mimetype="application/pdf",
    )
