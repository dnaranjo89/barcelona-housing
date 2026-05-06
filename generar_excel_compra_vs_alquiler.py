#!/usr/bin/env python3
"""
Genera un Excel con la calculadora Compra vs Alquiler.
Todas las celdas de cálculo usan FÓRMULAS de Excel (no valores fijos),
así puedes cambiar los parámetros y todo se recalcula automáticamente.
"""
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side, numbers
from openpyxl.utils import get_column_letter

wb = openpyxl.Workbook()

# ============================================================
# Estilos
# ============================================================
HEADER_FONT = Font(name="Calibri", bold=True, size=12, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
PARAM_FILL = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
INPUT_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
RESULT_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
WARN_FILL = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
BOLD = Font(name="Calibri", bold=True, size=11)
TITLE_FONT = Font(name="Calibri", bold=True, size=16, color="2F5496")
SECTION_FONT = Font(name="Calibri", bold=True, size=13, color="2F5496")
EUR_FMT = '#,##0.00 €'
EUR_FMT_0 = '#,##0 €'
PCT_FMT = '0.00%'
thin_border = Border(
    left=Side(style='thin'), right=Side(style='thin'),
    top=Side(style='thin'), bottom=Side(style='thin')
)


def style_range(ws, row, col_start, col_end, font=None, fill=None, fmt=None, border=None, align=None):
    for c in range(col_start, col_end + 1):
        cell = ws.cell(row=row, column=c)
        if font: cell.font = font
        if fill: cell.fill = fill
        if fmt: cell.number_format = fmt
        if border: cell.border = border
        if align: cell.alignment = align


def set_cell(ws, row, col, value, font=None, fill=None, fmt=None, border=None, align=None):
    cell = ws.cell(row=row, column=col, value=value)
    if font: cell.font = font
    if fill: cell.fill = fill
    if fmt: cell.number_format = fmt
    if border: cell.border = border
    if align: cell.alignment = align
    return cell


# ============================================================
# HOJA 1: PARÁMETROS Y RESUMEN
# ============================================================
ws1 = wb.active
ws1.title = "Parámetros"
ws1.sheet_properties.tabColor = "2F5496"
ws1.column_dimensions['A'].width = 3
ws1.column_dimensions['B'].width = 40
ws1.column_dimensions['C'].width = 20
ws1.column_dimensions['D'].width = 5
ws1.column_dimensions['E'].width = 40
ws1.column_dimensions['F'].width = 20

# Título
ws1.merge_cells('B1:F1')
set_cell(ws1, 1, 2, "CALCULADORA: ¿COMPRAR O ALQUILAR EN BARCELONA?", font=TITLE_FONT)

# --- Parámetros de entrada ---
r = 3
set_cell(ws1, r, 2, "DATOS DE LA VIVIENDA", font=SECTION_FONT)
r += 1

params = [
    ("Precio de la vivienda", 350000, EUR_FMT_0, "C4"),
    ("Entrada (%)", 0.20, PCT_FMT, "C5"),
    ("Tipo de interés anual", 0.025, PCT_FMT, "C6"),
    ("Plazo (años)", 25, '0', "C7"),
    ("Alquiler mensual equivalente", 1400, EUR_FMT_0, "C8"),
]
for i, (label, val, fmt, _) in enumerate(params):
    set_cell(ws1, r + i, 2, label, font=BOLD, fill=PARAM_FILL, border=thin_border)
    set_cell(ws1, r + i, 3, val, fill=INPUT_FILL, fmt=fmt, border=thin_border)

r = 10
set_cell(ws1, r, 2, "GASTOS COMO PROPIETARIO", font=SECTION_FONT)
r += 1
gastos = [
    ("Comunidad (€/mes)", 80, EUR_FMT_0, "C11"),
    ("IBI (€/año)", 900, EUR_FMT_0, "C12"),
    ("Seguro de hogar (€/año)", 350, EUR_FMT_0, "C13"),
    ("Mantenimiento (% del valor/año)", 0.01, PCT_FMT, "C14"),
    ("Gastos de compra (ITP, notaría...)", 0.105, PCT_FMT, "C15"),
    ("Gastos de reforma inicial (€)", 30000, EUR_FMT_0, "C16"),
]
for i, (label, val, fmt, _) in enumerate(gastos):
    set_cell(ws1, r + i, 2, label, font=BOLD, fill=PARAM_FILL, border=thin_border)
    set_cell(ws1, r + i, 3, val, fill=INPUT_FILL, fmt=fmt, border=thin_border)

r = 18
set_cell(ws1, r, 2, "PROYECCIONES", font=SECTION_FONT)
r += 1
# C19=subida_alq, C20=reval, C21=rent_alt
proyecciones = [
    ("Subida anual del alquiler", 0.03, PCT_FMT, "C19"),
    ("Revalorización vivienda (anual)", 0.02, PCT_FMT, "C20"),
    ("Rentabilidad alternativa inversión", 0.07, PCT_FMT, "C21"),
]
for i, (label, val, fmt, _) in enumerate(proyecciones):
    set_cell(ws1, r + i, 2, label, font=BOLD, fill=PARAM_FILL, border=thin_border)
    set_cell(ws1, r + i, 3, val, fill=INPUT_FILL, fmt=fmt, border=thin_border)

# --- Resultados calculados ---
r = 24
set_cell(ws1, r, 2, "RESULTADOS CALCULADOS", font=SECTION_FONT)
r += 1

# Nombres de celdas de parámetros para referencia
# C4=precio, C5=entrada%, C6=tipo, C7=plazo, C8=alquiler
# C11=comunidad, C12=IBI, C13=seguro, C14=manten%, C15=gastos_compra%, C16=reforma
# C19=subida_alq, C20=reval, C21=rent_alt

# Row 25: Entrada, 26: Gastos compra, 27: Reforma, 28: Desembolso, 29: Capital, 30: Cuota, 31: Manten, 32: Coste total, 33: Diff
results = [
    ("Entrada (€)", "=C4*C5"),
    ("Gastos de compra (€)", "=C4*C15"),
    ("Gastos de reforma (€)", "=C16"),
    ("Desembolso inicial total", "=C25+C26+C27"),
    ("Capital de la hipoteca", "=C4-C25"),
    ("Cuota mensual hipoteca", "=IF(C6=0, C29/(C7*12), C29*(C6/12)*(1+C6/12)^(C7*12)/((1+C6/12)^(C7*12)-1))"),
    ("Mantenimiento mensual", "=C4*C14/12"),
    ("Coste mensual TOTAL propietario", "=C30+C11+C12/12+C13/12+C31"),
    ("Diferencia vs alquiler (mes 1)", "=C32-C8"),
]
for i, (label, formula) in enumerate(results):
    row = r + i
    set_cell(ws1, row, 2, label, font=BOLD, fill=RESULT_FILL, border=thin_border)
    set_cell(ws1, row, 3, formula, fill=RESULT_FILL, fmt=EUR_FMT, border=thin_border)

r = 35
set_cell(ws1, r, 2, "VEREDICTO", font=SECTION_FONT)

# Mes 1
set_cell(ws1, r + 1, 2, "Coste mensual (mes 1)", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 1, 3, '=IF(C33<0, "✅ Comprar es más barato", "⚠️ Comprar es más caro")',
         font=BOLD, fill=RESULT_FILL, border=thin_border)
set_cell(ws1, r + 1, 5, "Diferencia mensual:", font=BOLD)
set_cell(ws1, r + 1, 6, "=C33", fmt=EUR_FMT, font=BOLD)

# Año en que el coste mensual de comprar < alquilar
set_cell(ws1, r + 3, 2, "Año en que comprar sale más barato al mes", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 3, 3,
         '=IFERROR(CEILING(MATCH(TRUE,INDEX(Evolución!L2:L301>Evolución!K2:K301,0),0)/12,1), "Nunca")',
         font=BOLD, fill=RESULT_FILL, border=thin_border)
set_cell(ws1, r + 3, 5, "(cuando la cuota fija + gastos < alquiler creciente)", font=Font(italic=True, color="666666"))

# Breakeven cash flow
set_cell(ws1, r + 5, 2, "Año breakeven cash flow", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 5, 3,
         '=IFERROR(MATCH(TRUE,INDEX(\'Resumen Anual\'!D2:D26>0,0),0), "Nunca (en el plazo)")',
         font=BOLD, fill=RESULT_FILL, border=thin_border)
set_cell(ws1, r + 5, 5, "(año en que lo ahorrado comprando supera lo gastado de más)", font=Font(italic=True, color="666666"))

# Total pagado en todo el plazo
set_cell(ws1, r + 7, 2, "Total pagado comprando (gastos mensuales)", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 7, 3, "=SUM(Evolución!K2:K301)", fmt=EUR_FMT_0, font=BOLD, fill=RESULT_FILL, border=thin_border)
set_cell(ws1, r + 8, 2, "Total pagado alquilando", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 8, 3, "=SUM(Evolución!L2:L301)", fmt=EUR_FMT_0, font=BOLD, fill=RESULT_FILL, border=thin_border)
set_cell(ws1, r + 9, 2, "Diferencia total (Compra - Alquiler)", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 9, 3, "=C42-C43", fmt=EUR_FMT_0, font=BOLD, fill=RESULT_FILL, border=thin_border)

# Patrimonio final
set_cell(ws1, r + 11, 2, "PATRIMONIO AL FINAL DEL PLAZO", font=SECTION_FONT)
set_cell(ws1, r + 12, 2, "Patrimonio propietario (valor vivienda - deuda)", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 12, 3, "=Evolución!O301", fmt=EUR_FMT_0, font=BOLD, fill=RESULT_FILL, border=thin_border)
set_cell(ws1, r + 13, 2, "Patrimonio inquilino (cartera inversión)", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 13, 3, "=Evolución!P301", fmt=EUR_FMT_0, font=BOLD, fill=RESULT_FILL, border=thin_border)
set_cell(ws1, r + 14, 2, "Diferencia patrimonios", font=BOLD, fill=PARAM_FILL, border=thin_border)
set_cell(ws1, r + 14, 3, "=C47-C48", fmt=EUR_FMT_0, font=BOLD, fill=RESULT_FILL, border=thin_border)

# Veredicto final
set_cell(ws1, r + 16, 2,
         '=IF(C47>C48, "✅ COMPRAR genera más patrimonio a largo plazo", "⚠️ ALQUILAR + INVERTIR genera más patrimonio a largo plazo")',
         font=Font(bold=True, size=13, color="2F5496"), fill=RESULT_FILL)
set_cell(ws1, r + 17, 2,
         '=IF(C47>C48, "Comprar te deja "&TEXT(C49,"#,##0")&" € más de patrimonio", "Alquilar+invertir te deja "&TEXT(ABS(C49),"#,##0")&" € más de patrimonio")',
         font=Font(bold=True, size=11), fill=RESULT_FILL)

# ============================================================
# HOJA 2: EVOLUCIÓN MES A MES (con fórmulas)
# ============================================================
ws2 = wb.create_sheet("Evolución")
ws2.sheet_properties.tabColor = "548235"

headers = [
    "Mes", "Año", "Cuota", "Intereses", "Amortización",
    "Capital pendiente", "Comunidad", "IBI (mens.)", "Seguro (mens.)",
    "Mantenimiento", "Coste TOTAL propietario", "Alquiler",
    "Diferencia (Compra-Alq)", "Valor vivienda", "Patrimonio propietario",
    "Patrimonio inquilino", "Diferencia patrimonios"
]

for c, h in enumerate(headers, 1):
    set_cell(ws2, 1, c, h, font=HEADER_FONT, fill=HEADER_FILL, border=thin_border,
             align=Alignment(horizontal='center', wrap_text=True))
    ws2.column_dimensions[get_column_letter(c)].width = 18

total_meses = 25 * 12  # usamos C7 de Parámetros pero para formulas we reference it

# Row 2 = mes 1
for m in range(1, total_meses + 1):
    r = m + 1
    P = "Parámetros"

    # A: Mes
    set_cell(ws2, r, 1, m)
    # B: Año
    ws2.cell(row=r, column=2, value=f"=CEILING(A{r}/12,1)")

    # C: Cuota (referencia a Parámetros!C30)
    ws2.cell(row=r, column=3, value=f"=Parámetros!C30")
    ws2[f'C{r}'].number_format = EUR_FMT

    if m == 1:
        # D: Intereses = capital_hipoteca * tipo/12
        ws2.cell(row=r, column=4, value=f"=Parámetros!C29*Parámetros!C6/12")
        # F: Capital pendiente = capital - amortización
        ws2.cell(row=r, column=6, value=f"=Parámetros!C29-E{r}")
        # L: Alquiler = alquiler base
        ws2.cell(row=r, column=12, value=f"=Parámetros!C8")
        # N: Valor vivienda
        ws2.cell(row=r, column=14, value=f"=Parámetros!C4*(1+Parámetros!C20/12)")
        # P: Patrimonio inquilino = desembolso_inicial*(1+rent/12) + ahorro/gasto del mes
        # Si comprar cuesta más (K>L), el inquilino ahorra K-L y lo invierte
        # Si alquilar cuesta más (L>K), el inquilino retira de su cartera
        ws2.cell(row=r, column=16, value=f"=Parámetros!C28*(1+Parámetros!C21/12)+(K{r}-L{r})")
    else:
        # D: Intereses = capital_pendiente_anterior * tipo/12
        ws2.cell(row=r, column=4, value=f"=F{r-1}*Parámetros!C6/12")
        # F: Capital pendiente
        ws2.cell(row=r, column=6, value=f"=F{r-1}-E{r}")
        # L: Alquiler (sube cada 12 meses)
        ws2.cell(row=r, column=12, value=f"=IF(MOD(A{r}-1,12)=0, L{r-1}*(1+Parámetros!C19), L{r-1})")
        # N: Valor vivienda (revalorización mensual)
        ws2.cell(row=r, column=14, value=f"=N{r-1}*(1+Parámetros!C20/12)")
        # P: Patrimonio inquilino (crece con rentabilidad + ahorro neto del mes)
        ws2.cell(row=r, column=16, value=f"=P{r-1}*(1+Parámetros!C21/12)+(K{r}-L{r})")

    # E: Amortización = cuota - intereses
    ws2.cell(row=r, column=5, value=f"=C{r}-D{r}")

    # G: Comunidad
    ws2.cell(row=r, column=7, value=f"=Parámetros!C11")
    # H: IBI mensualizado
    ws2.cell(row=r, column=8, value=f"=Parámetros!C12/12")
    # I: Seguro mensualizado
    ws2.cell(row=r, column=9, value=f"=Parámetros!C13/12")
    # J: Mantenimiento (crece con valor vivienda)
    ws2.cell(row=r, column=10, value=f"=N{r}*Parámetros!C14/12")

    # K: Coste total propietario
    ws2.cell(row=r, column=11, value=f"=C{r}+G{r}+H{r}+I{r}+J{r}")

    # M: Diferencia compra - alquiler
    ws2.cell(row=r, column=13, value=f"=K{r}-L{r}")

    # O: Patrimonio propietario = valor vivienda - capital pendiente
    ws2.cell(row=r, column=15, value=f"=N{r}-F{r}")

    # Q: Diferencia patrimonios
    ws2.cell(row=r, column=17, value=f"=O{r}-P{r}")

    # Formato numérico
    for col in [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17]:
        ws2.cell(row=r, column=col).number_format = EUR_FMT

# ============================================================
# HOJA 3: RESUMEN ANUAL
# ============================================================
ws3 = wb.create_sheet("Resumen Anual")
ws3.sheet_properties.tabColor = "BF8F00"

anual_headers = [
    "Año", "Coste anual propietario", "Coste anual alquiler",
    "Ahorro acumulado compra", "Valor vivienda",
    "Capital pendiente", "Patrimonio propietario",
    "Patrimonio inquilino", "Diferencia (Compra - Alq)"
]

for c, h in enumerate(anual_headers, 1):
    set_cell(ws3, 1, c, h, font=HEADER_FONT, fill=HEADER_FILL, border=thin_border,
             align=Alignment(horizontal='center', wrap_text=True))
    ws3.column_dimensions[get_column_letter(c)].width = 22

for y in range(1, 26):
    r = y + 1
    first_month_row = (y - 1) * 12 + 2  # fila del primer mes del año en Evolución
    last_month_row = first_month_row + 11  # 12 meses exactos

    # A: Año
    set_cell(ws3, r, 1, y)
    # B: Coste anual propietario = suma directa de los 12 meses
    ws3.cell(row=r, column=2, value=f"=SUM(Evolución!K{first_month_row}:K{last_month_row})")
    # C: Coste anual alquiler
    ws3.cell(row=r, column=3, value=f"=SUM(Evolución!L{first_month_row}:L{last_month_row})")
    # D: Ahorro acumulado (incluye desembolso inicial como coste del comprador)
    if y == 1:
        ws3.cell(row=r, column=4, value=f"=C{r}-B{r}-Parámetros!C28")
    else:
        ws3.cell(row=r, column=4, value=f"=D{r-1}+C{r}-B{r}")
    # E: Valor vivienda (último mes del año)
    ws3.cell(row=r, column=5, value=f"=Evolución!N{last_month_row}")
    # F: Capital pendiente
    ws3.cell(row=r, column=6, value=f"=Evolución!F{last_month_row}")
    # G: Patrimonio propietario
    ws3.cell(row=r, column=7, value=f"=Evolución!O{last_month_row}")
    # H: Patrimonio inquilino
    ws3.cell(row=r, column=8, value=f"=Evolución!P{last_month_row}")
    # I: Diferencia
    ws3.cell(row=r, column=9, value=f"=G{r}-H{r}")

    for col in range(2, 10):
        ws3.cell(row=r, column=col).number_format = EUR_FMT_0
        ws3.cell(row=r, column=col).border = thin_border

# Fila de totales
r_total = 27
set_cell(ws3, r_total, 1, "TOTAL", font=BOLD, fill=RESULT_FILL, border=thin_border)
for col in [2, 3]:
    ws3.cell(row=r_total, column=col, value=f"=SUM({get_column_letter(col)}2:{get_column_letter(col)}26)")
    ws3.cell(row=r_total, column=col).font = BOLD
    ws3.cell(row=r_total, column=col).fill = RESULT_FILL
    ws3.cell(row=r_total, column=col).number_format = EUR_FMT_0
    ws3.cell(row=r_total, column=col).border = thin_border

# Veredicto final
r = 29
ws3.merge_cells(f'A{r}:I{r}')
set_cell(ws3, r, 1,
         '=IF(G26>H26, "✅ Después de 25 años, COMPRAR genera más patrimonio", "⚠️ Después de 25 años, ALQUILAR + INVERTIR genera más patrimonio")',
         font=Font(bold=True, size=14, color="2F5496"))

# ============================================================
# Guardar
# ============================================================
output_path = "/home/davidnar/personal/declaracion-renta-2025/calculadora_compra_vs_alquiler.xlsx"
wb.save(output_path)
print(f"✅ Excel generado: {output_path}")
print("   Abre el archivo y modifica las celdas amarillas en la hoja 'Parámetros'.")
print("   Todas las demás celdas se recalculan automáticamente.")
