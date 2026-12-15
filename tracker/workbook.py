"""Write the figures into the template's layout. No calculation happens here."""
import openpyxl

from . import config, metrics

FIRST_ROW = 5   # first brand row on both sheets


def write(result, path, template=config.TEMPLATE):
    wb = openpyxl.load_workbook(template)
    label = metrics.month_label(result.month)

    ws = wb["Summary"]
    ws["A2"] = f"Data month: {label}"
    for i, row in enumerate(result.summary.itertuples(index=False)):
        for j, value in enumerate(row):
            cell = ws.cell(FIRST_ROW + i, 1 + j, value)
            if isinstance(value, float):
                cell.number_format = "0.0"
            if j > 0:
                cell.alignment = openpyxl.styles.Alignment(horizontal="right")
    notes = [text for first_month, text in config.FOOTNOTES if result.month >= first_month]
    for k, text in enumerate(notes):
        ws.cell(14 + k, 1, text)

    ws = wb["Trend"]
    ws["A2"] = f"Periods ending: {label}"
    for j, col in enumerate(result.trend.columns[1:]):
        ws.cell(4, 2 + j, col)
        for i, value in enumerate(result.trend[col]):
            cell = ws.cell(FIRST_ROW + i, 2 + j, value)
            cell.alignment = openpyxl.styles.Alignment(horizontal="right")
            if isinstance(value, float):
                cell.number_format = "0.0"

    wb.save(path)
    return path
