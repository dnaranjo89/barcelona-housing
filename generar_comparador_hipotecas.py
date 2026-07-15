#!/usr/bin/env python3
"""
Genera un Excel para comparar hipotecas en visitas a bancos.
Hojas:
  1. Mi situación  - parámetros base (precio, plazo, ahorros)
  2. Productos vinculados  - evalúa si cada bonificación compensa
  3. Comparador ofertas    - 1 fila por banco con cuota, TAE, coste total
  4. Checklist visita      - qué pedir y verificar
  5. Cláusulas a revisar   - puntos legales en la FEIN

Uso:
    python generar_comparador_hipotecas.py
"""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.comments import Comment

# ──────────────────────────────────────────────────────────────────
# Estilos
# ──────────────────────────────────────────────────────────────────
TITLE = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
H1    = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
H2    = Font(name="Calibri", size=11, bold=True)
BOLD  = Font(bold=True)
ITAL  = Font(italic=True, color="555555", size=9)

NAVY   = PatternFill("solid", fgColor="1F3A5F")
BLUE   = PatternFill("solid", fgColor="4472C4")
GREY   = PatternFill("solid", fgColor="D9D9D9")
LIGHT  = PatternFill("solid", fgColor="EAF1FB")
GREEN  = PatternFill("solid", fgColor="C6EFCE")
RED    = PatternFill("solid", fgColor="FFC7CE")
YELLOW = PatternFill("solid", fgColor="FFEB9C")

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT   = Alignment(horizontal="left",   vertical="center", wrap_text=True)
RIGHT  = Alignment(horizontal="right",  vertical="center")

THIN = Side(style="thin", color="999999")
BOX  = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def style_header(ws, row, cols, fill=BLUE, font=H1):
    for c in range(1, cols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = fill
        cell.font = font
        cell.alignment = CENTER
        cell.border = BOX


def title_row(ws, row, text, span):
    ws.cell(row=row, column=1, value=text).font = TITLE
    ws.cell(row=row, column=1).fill = NAVY
    ws.cell(row=row, column=1).alignment = CENTER
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
    ws.row_dimensions[row].height = 28


def set_widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ──────────────────────────────────────────────────────────────────
wb = Workbook()

# =================================================================
# HOJA 1 — MI SITUACIÓN
# =================================================================
ws1 = wb.active
ws1.title = "1. Mi situación"
set_widths(ws1, [38, 18, 50])

title_row(ws1, 1, "📋 MI SITUACIÓN — parámetros base", 3)

base_rows = [
    ("Concepto", "Valor", "Notas"),
    ("Precio vivienda (€)", 388000, "Precio negociado de compra"),
    ("Valor referencia Catastro (€)", 0, "Pídelo en sede.catastro — ITP se calcula sobre el mayor"),
    ("% entrada propio", 0.20, "Lo habitual: 20%. Más = mejores condiciones"),
    ("Entrada (€)", "=B3*B5", ""),
    ("Hipoteca solicitada (€)", "=B3-B6", "Capital a financiar"),
    ("LTV (%)", "=B7/B3", "Loan-to-Value. >80% encarece tipos"),
    ("ITP Cataluña (10%)", "=MAX(B3,B4)*0.1", "Sobre el mayor de precio o valor referencia"),
    ("Notaría + registro + gestoría (€)", "=B3*0.015", "Aprox 1,5% del precio"),
    ("Reforma estimada (€)", 50000, "Pide presupuesto antes de firmar"),
    ("Mobiliario / mudanza (€)", 5000, ""),
    ("AHORRO TOTAL NECESARIO (€)", "=B6+B9+B10+B11+B12", "Suma de todo lo anterior"),
    ("", "", ""),
    ("Plazo deseado (años)", 30, "25-30 estándar. Más plazo = más interés total"),
    ("Edad solicitante 1 (al firmar)", 0, ""),
    ("Edad solicitante 2 (al firmar)", 0, ""),
    ("Ingresos netos mensuales conjuntos (€)", 0, "Banco busca cuota ≤ 30-35% de ingresos"),
    ("Cuota máx. recomendable (35% ingresos)", "=B18*0.35", ""),
    ("Cuota máx. ESTRICTA (30% ingresos)", "=B18*0.30", ""),
    ("Otras deudas mensuales (€)", 0, "Coches, préstamos, tarjetas"),
]

start = 2
for i, (a, b, c) in enumerate(base_rows):
    r = start + i
    ws1.cell(row=r, column=1, value=a).font = BOLD if i == 0 or "TOTAL" in str(a) or "máx" in str(a).lower() else None
    ws1.cell(row=r, column=2, value=b)
    ws1.cell(row=r, column=3, value=c).font = ITAL
    if i == 0:
        for c_ in range(1, 4):
            ws1.cell(row=r, column=c_).fill = GREY
            ws1.cell(row=r, column=c_).font = H2
    if "(€)" in str(a):
        ws1.cell(row=r, column=2).number_format = '#,##0 "€"'
    if "(%)" in str(a) or "% " in str(a) or "LTV" in str(a):
        ws1.cell(row=r, column=2).number_format = '0.00%'
    ws1.cell(row=r, column=2).alignment = RIGHT
    ws1.cell(row=r, column=2).border = BOX
    ws1.cell(row=r, column=1).border = BOX
    ws1.cell(row=r, column=3).border = BOX

# Highlight key cells
for r in (13, 19, 20):
    ws1.cell(row=r, column=2).fill = YELLOW
    ws1.cell(row=r, column=2).font = BOLD

# Nota
ws1.cell(row=24, column=1,
         value="💡 Rellena las celdas amarillas y azules. El resto se calcula solo. "
               "Estos valores son la BASE que llevarás a cada banco.").font = ITAL
ws1.merge_cells(start_row=24, start_column=1, end_row=24, end_column=3)


# =================================================================
# HOJA 2 — PRODUCTOS VINCULADOS (descartar antes de ir)
# =================================================================
ws2 = wb.create_sheet("2. Productos vinculados")
set_widths(ws2, [32, 14, 14, 14, 18, 18, 14, 40])

title_row(ws2, 1, "🎯 ¿VALE LA PENA cada bonificación? — RELLENA ANTES DE IR AL BANCO", 8)

ws2.cell(row=2, column=1, value=(
    "Cada banco te bonifica el tipo (ej. -0.20%) si contratas un producto. "
    "Aquí calculas si el AHORRO en cuota supera el COSTE del producto. "
    "Si la columna 'Compensa' sale ❌ → descártalo de entrada."
)).font = ITAL
ws2.merge_cells(start_row=2, start_column=1, end_row=2, end_column=8)
ws2.row_dimensions[2].height = 30

headers = ["Producto", "Bonif. típica (%)", "Coste anual (€)", "Capital pendiente medio (€)",
           "Ahorro intereses anual (€)", "Ahorro neto anual (€)", "Compensa", "Comentario"]
for i, h in enumerate(headers, 1):
    c = ws2.cell(row=4, column=i, value=h)
    c.font = H1; c.fill = BLUE; c.alignment = CENTER; c.border = BOX
ws2.row_dimensions[4].height = 30

# Capital pendiente medio = aprox 60% del capital inicial (a lo largo de la vida del préstamo)
productos = [
    # producto, bonif%, coste anual, capital_pendiente_formula
    ("Nómina domiciliada",            0.0050, 0,   "='1. Mi situación'!B7*0.6",
     "Suele ser obligatoria. Coste 0 → siempre compensa"),
    ("Recibos domiciliados",          0.0010, 0,   "='1. Mi situación'!B7*0.6",
     "Sin coste. Acepta"),
    ("Tarjeta crédito (gasto mín.)",  0.0010, 30,  "='1. Mi situación'!B7*0.6",
     "Verifica gasto mínimo y comisión mantenimiento"),
    ("Seguro de hogar (banco)",       0.0050, 350, "='1. Mi situación'!B7*0.6",
     "Compara con aseguradoras externas (~200-280€)"),
    ("Seguro de vida",                0.0050, 500, "='1. Mi situación'!B7*0.6",
     "❗ Sube cada año con la edad. Suele NO compensar"),
    ("Seguro protección de pagos",    0.0020, 400, "='1. Mi situación'!B7*0.6",
     "❗ Casi nunca compensa, márgen banco enorme"),
    ("Plan de pensiones (aport. mín.)", 0.0010, 0, "='1. Mi situación'!B7*0.6",
     "Si ibas a hacerlo de todos modos, gratis. Si no, considera coste oportunidad"),
    ("Alarma (Securitas, Movistar)",  0.0010, 600, "='1. Mi situación'!B7*0.6",
     "❗ Casi nunca compensa. ~50€/mes"),
    ("Fondos de inversión / valores", 0.0010, 0,   "='1. Mi situación'!B7*0.6",
     "Si el banco cobra comisiones altas, sale caro indirectamente"),
    ("Tarjetas adicionales / gestor premium", 0.0010, 0, "='1. Mi situación'!B7*0.6",
     "Sin coste suelen ser aceptables"),
]

start = 5
for i, (nom, bon, cost, cap_form, com) in enumerate(productos):
    r = start + i
    ws2.cell(row=r, column=1, value=nom).font = BOLD
    ws2.cell(row=r, column=2, value=bon).number_format = "0.00%"
    ws2.cell(row=r, column=3, value=cost).number_format = '#,##0 "€"'
    ws2.cell(row=r, column=4, value=cap_form).number_format = '#,##0 "€"'
    ws2.cell(row=r, column=5, value=f"=D{r}*B{r}").number_format = '#,##0 "€"'
    ws2.cell(row=r, column=6, value=f"=E{r}-C{r}").number_format = '#,##0 "€"'
    ws2.cell(row=r, column=7,
             value=f'=IF(F{r}>50,"✅ SÍ",IF(F{r}>-50,"⚠️ Marginal","❌ NO"))')
    ws2.cell(row=r, column=7).alignment = CENTER
    ws2.cell(row=r, column=7).font = BOLD
    ws2.cell(row=r, column=8, value=com).font = ITAL
    for c_ in range(1, 9):
        ws2.cell(row=r, column=c_).border = BOX

# Conditional formatting on column 'Compensa'
last = start + len(productos) - 1
ws2.conditional_formatting.add(
    f"G{start}:G{last}",
    FormulaRule(formula=[f'ISNUMBER(SEARCH("✅",G{start}))'], fill=GREEN))
ws2.conditional_formatting.add(
    f"G{start}:G{last}",
    FormulaRule(formula=[f'ISNUMBER(SEARCH("❌",G{start}))'], fill=RED))
ws2.conditional_formatting.add(
    f"G{start}:G{last}",
    FormulaRule(formula=[f'ISNUMBER(SEARCH("⚠️",G{start}))'], fill=YELLOW))

# Total bonificación máxima si aceptas todos
totals_row = last + 2
ws2.cell(row=totals_row, column=1, value="TOTAL si aceptas TODOS los productos:").font = BOLD
ws2.cell(row=totals_row, column=2, value=f"=SUM(B{start}:B{last})").number_format = "0.00%"
ws2.cell(row=totals_row, column=3, value=f"=SUM(C{start}:C{last})").number_format = '#,##0 "€"'
ws2.cell(row=totals_row, column=5, value=f"=SUM(E{start}:E{last})").number_format = '#,##0 "€"'
ws2.cell(row=totals_row, column=6, value=f"=SUM(F{start}:F{last})").number_format = '#,##0 "€"'
for c_ in range(1, 9):
    ws2.cell(row=totals_row, column=c_).fill = GREY
    ws2.cell(row=totals_row, column=c_).font = BOLD
    ws2.cell(row=totals_row, column=c_).border = BOX

# Resumen "qué llevar al banco"
note_row = totals_row + 2
ws2.cell(row=note_row, column=1, value=(
    "📌 ESTRATEGIA: lleva esta tabla al banco. Pídeles bonificación de cada producto. "
    "Negocia primero los que sí compensan. Rechaza los ❌ de entrada."
)).font = ITAL
ws2.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=8)


# =================================================================
# HOJA 3 — COMPARADOR DE OFERTAS (6 combinaciones por banco)
# =================================================================
ws3 = wb.create_sheet("3. Comparador ofertas")

cols = [
    "Banco",                                # A
    "Combinación",                          # B
    "Plazo (años)",                         # C
    "TIN inicial (%)",                      # D
    "TIN tramo variable (%)",               # E   (solo mixta/variable)
    "Diferencial s/ Euribor (%)",           # F   (solo mixta/variable, informativo)
    "TAE bonificada (%)",                   # G
    "TAE SIN bonificaciones (%)",           # H
    "Comisión apertura (%)",                # I
    "Coste anual productos vinculados (€)", # J
    "Cuota mensual estimada (€)",           # K
    "Coste total intereses (€)",            # L
    "Coste total + productos (€)",          # M
    "% ingresos consumidos",                # N
    "Comisión amort. parcial (%)",          # O
    "Comisión cancelación total (%)",       # P
    "Notas / condiciones",                  # Q
]
set_widths(ws3, [14, 32, 9, 11, 12, 13, 12, 13, 12, 16, 14, 16, 16, 12, 13, 13, 35])

title_row(ws3, 1, "🏦 COMPARADOR DE OFERTAS — 6 combinaciones por banco", len(cols))

# Subtítulo
ws3.cell(row=2, column=1, value=(
    "Por cada banco pide ESTAS 6 combinaciones. Rellena las celdas blancas (TIN, comisiones, "
    "coste productos). Las grises se calculan solas. La mejor oferta global se resalta en VERDE."
)).font = ITAL
ws3.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(cols))
ws3.row_dimensions[2].height = 32

# Cabecera columnas
for i, h in enumerate(cols, 1):
    c = ws3.cell(row=4, column=i, value=h)
    c.font = H1; c.fill = BLUE; c.alignment = CENTER; c.border = BOX
ws3.row_dimensions[4].height = 50

# Las 6 combinaciones a pedir en CADA banco
combinaciones = [
    ("1. Fija 30 años · BONIFICADA",                  30, "fija",     "Aceptas bonificaciones ✅ del Hoja 2"),
    ("2. Fija 30 años · SIN bonificaciones",          30, "fija",     "Por Ley 5/2019 te la deben ofrecer"),
    ("3. Mixta 10 años fijo + variable · bonificada", 30, "mixta10",  "Tramo fijo bajo, después Euribor + dif"),
    ("4. Variable · bonificada",                      30, "variable", "Euribor + diferencial desde día 1"),
    ("5. Fija 25 años · bonificada",                  25, "fija",     "Cuánto pesa el plazo en intereses"),
    ("6. Mixta 5 ó 15 años · bonificada (elige)",     30, "mixta",    "Según horizonte: <5 años → mixta 5; +tranquilidad → mixta 15"),
]

# Lista de bancos a visitar
ejemplos = ["📘 EJEMPLO — BancoFictio S.A. (no rellenar, solo referencia)",
            "CaixaBank", "BBVA", "Sabadell", "ING / Openbank", "Broker (Trioteca/Hipoo)"]

# Datos pre-rellenados para el banco EJEMPLO (mayo 2026, valores realistas)
# Indice 0..5 corresponde a las 6 combinaciones en el mismo orden
DEMO_DATA = {
    # combo_idx: (TIN, TAE_bonif, TAE_sin_bonif, apertura%, productos €/año, amort%, cancel%)
    0: (0.0295, 0.0310, 0.0355, 0.000, 450, 0.0050, 0.0200),  # Fija 30 bonif
    1: (0.0345, 0.0355, 0.0355, 0.000,   0, 0.0050, 0.0200),  # Fija 30 sin bonif
    2: (0.0245, 0.0305, 0.0345, 0.000, 450, 0.0050, 0.0200),  # Mixta 10
    3: (0.0259, 0.0290, 0.0330, 0.000, 450, 0.0015, 0.0025),  # Variable (Eur 2.0+0.59)
    4: (0.0285, 0.0300, 0.0345, 0.000, 450, 0.0050, 0.0200),  # Fija 25 bonif
    5: (0.0270, 0.0315, 0.0355, 0.000, 450, 0.0050, 0.0200),  # Mixta 15
}
DEMO_NOTES = {
    0: "30y · TIN 2.95%/TAE 3.10% · acepta nómina+hogar+vida",
    1: "30y · sin productos. Útil para comparar valor real bonificación",
    2: "10y fijo al 2.45%, después Euribor + 0.85%. Tu opción si vendes <15y",
    3: "Euribor 2.00% + dif. 0.59% = 2.59% inicial. Riesgo: si Eur sube al 4% cuota +290€",
    4: "25y · TIN 2.85% · cuota más alta pero -28k€ intereses vs 30y",
    5: "15y fijo al 2.70%, después Euribor + 0.85%. Más tranquilidad",
}

current_row = 5

for banco_idx, banco in enumerate(ejemplos):
    # Fila cabecera del banco (merge sobre 17 cols)
    ws3.cell(row=current_row, column=1, value=f"🏦 {banco}").font = H1
    for c_ in range(1, len(cols) + 1):
        ws3.cell(row=current_row, column=c_).fill = NAVY
        ws3.cell(row=current_row, column=c_).font = H1
    ws3.merge_cells(start_row=current_row, start_column=1,
                    end_row=current_row, end_column=len(cols))
    ws3.row_dimensions[current_row].height = 22
    current_row += 1

    block_start = current_row

    for combo_idx, (nombre, plazo, tipo, nota) in enumerate(combinaciones):
        r = current_row
        ws3.cell(row=r, column=1, value=banco).font = BOLD
        ws3.cell(row=r, column=2, value=nombre).font = BOLD
        ws3.cell(row=r, column=2).alignment = LEFT
        ws3.cell(row=r, column=3, value=plazo)
        # Pre-rellenar el bloque EJEMPLO con datos realistas (mayo 2026)
        if banco_idx == 0 and combo_idx in DEMO_DATA:
            tin, tae_b, tae_s, apert, prod, amort, cancel = DEMO_DATA[combo_idx]
            ws3.cell(row=r, column=4, value=tin)        # D TIN inicial
            if tipo == "mixta10":
                ws3.cell(row=r, column=5, value=0.0285) # E TIN tramo variable estimado (Eur+0.85)
                ws3.cell(row=r, column=6, value=0.0085) # F diferencial
            elif tipo == "mixta":
                ws3.cell(row=r, column=5, value=0.0285)
                ws3.cell(row=r, column=6, value=0.0085)
            elif tipo == "variable":
                ws3.cell(row=r, column=6, value=0.0059) # F diferencial
            ws3.cell(row=r, column=7, value=tae_b)      # G TAE bonif
            ws3.cell(row=r, column=8, value=tae_s)      # H TAE sin bonif
            ws3.cell(row=r, column=9, value=apert)      # I apertura
            ws3.cell(row=r, column=10, value=prod)      # J productos €/año
            ws3.cell(row=r, column=15, value=amort)     # O amort. parcial
            ws3.cell(row=r, column=16, value=cancel)    # P cancelación
            ws3.cell(row=r, column=17, value=DEMO_NOTES[combo_idx]).font = ITAL
            # Marcar visualmente el bloque ejemplo con fondo suave
            for c_ in range(1, len(cols) + 1):
                if ws3.cell(row=r, column=c_).fill.fgColor.rgb in (None, "00000000"):
                    ws3.cell(row=r, column=c_).fill = PatternFill(
                        "solid", fgColor="FFF8E7")  # crema suave
        # Capital lo cogemos siempre de Hoja 1
        # Cuota = PMT(TIN/12, plazo*12, -capital). Usamos TIN inicial (col D)
        ws3.cell(row=r, column=11,
                 value=f"=IFERROR(IF(D{r}=\"\",\"\",PMT(D{r}/12,C{r}*12,-'1. Mi situación'!$B$7)),\"\")")
        # Coste total intereses = cuota * meses - capital
        ws3.cell(row=r, column=12,
                 value=f"=IFERROR(IF(K{r}=\"\",\"\",K{r}*C{r}*12-'1. Mi situación'!$B$7),\"\")")
        # Coste total + productos = intereses + productos€/año*plazo + comisión apertura
        ws3.cell(row=r, column=13,
                 value=f"=IFERROR(IF(K{r}=\"\",\"\",L{r}+J{r}*C{r}+I{r}*'1. Mi situación'!$B$7),\"\")")
        # % ingresos consumidos
        ws3.cell(row=r, column=14,
                 value=f"=IFERROR(IF(OR(K{r}=\"\",'1. Mi situación'!$B$18=0),\"\",K{r}/'1. Mi situación'!$B$18),\"\")")
        ws3.cell(row=r, column=17, value=nota).font = ITAL
        # Para combinación 2 (sin bonif), poner 0 en coste productos por defecto
        if nombre.startswith("2. "):
            ws3.cell(row=r, column=10, value=0)
        # Para variable/mixta, dejar pista en notas
        current_row += 1

    # Aplicar formato a las filas del bloque
    for r in range(block_start, current_row):
        for col, fmt in [(4, "0.00%"), (5, "0.00%"), (6, "0.00%"),
                         (7, "0.00%"), (8, "0.00%"), (9, "0.00%"),
                         (14, "0.00%"),
                         (10, '#,##0 "€"'), (11, '#,##0.00 "€"'),
                         (12, '#,##0 "€"'), (13, '#,##0 "€"'),
                         (15, "0.00%"), (16, "0.00%")]:
            ws3.cell(row=r, column=col).number_format = fmt
        # Bordes
        for col in range(1, len(cols) + 1):
            ws3.cell(row=r, column=col).border = BOX
        # Sombrear celdas calculadas (gris claro)
        for col in (11, 12, 13, 14):
            ws3.cell(row=r, column=col).fill = LIGHT
        ws3.row_dimensions[r].height = 24

    # Subtotal "mejor combinación de este banco"
    ws3.cell(row=current_row, column=2, value="↳ MEJOR oferta de este banco:").font = BOLD
    ws3.cell(row=current_row, column=2).alignment = RIGHT
    ws3.cell(row=current_row, column=13,
             value=f'=IFERROR(MIN(M{block_start}:M{current_row-1}),"")').number_format = '#,##0 "€"'
    ws3.cell(row=current_row, column=13).font = BOLD
    ws3.cell(row=current_row, column=13).fill = YELLOW
    for c_ in range(1, len(cols) + 1):
        ws3.cell(row=current_row, column=c_).border = BOX
        if c_ != 13:
            ws3.cell(row=current_row, column=c_).fill = GREY
    current_row += 1

    # Espacio entre bancos
    current_row += 1

# ─────────────────────────────────────────────────────────────────
# Resumen final - mejor oferta GLOBAL
# ─────────────────────────────────────────────────────────────────
data_first = 6  # primera fila de datos
data_last  = current_row - 2

current_row += 1
ws3.cell(row=current_row, column=1, value="🏆 MEJOR OFERTA GLOBAL").font = TITLE
ws3.cell(row=current_row, column=1).fill = NAVY
ws3.cell(row=current_row, column=1).alignment = CENTER
ws3.merge_cells(start_row=current_row, start_column=1,
                end_row=current_row, end_column=6)
ws3.row_dimensions[current_row].height = 26
current_row += 1

# Para extraer banco+combinación, usamos solo filas con datos numéricos
# (las filas "subtotal" tienen B = "↳ MEJOR..." → no son combinaciones reales)
range_cost = f"M{data_first}:M{data_last}"

ws3.cell(row=current_row, column=1, value="Banco:").font = BOLD
ws3.cell(row=current_row, column=2,
         value=f'=IFERROR(INDEX(A{data_first}:A{data_last},MATCH(MIN({range_cost}),{range_cost},0)),"")')
ws3.cell(row=current_row, column=2).fill = GREEN
ws3.cell(row=current_row, column=2).font = BOLD
current_row += 1
ws3.cell(row=current_row, column=1, value="Combinación:").font = BOLD
ws3.cell(row=current_row, column=2,
         value=f'=IFERROR(INDEX(B{data_first}:B{data_last},MATCH(MIN({range_cost}),{range_cost},0)),"")')
ws3.cell(row=current_row, column=2).fill = GREEN
current_row += 1
ws3.cell(row=current_row, column=1, value="Coste total + productos:").font = BOLD
ws3.cell(row=current_row, column=2,
         value=f'=IFERROR(MIN({range_cost}),"")').number_format = '#,##0 "€"'
ws3.cell(row=current_row, column=2).fill = GREEN
ws3.cell(row=current_row, column=2).font = BOLD
current_row += 1
ws3.cell(row=current_row, column=1, value="Cuota mensual:").font = BOLD
ws3.cell(row=current_row, column=2,
         value=f'=IFERROR(INDEX(K{data_first}:K{data_last},MATCH(MIN({range_cost}),{range_cost},0)),"")').number_format = '#,##0.00 "€"'
ws3.cell(row=current_row, column=2).fill = GREEN
current_row += 1
ws3.cell(row=current_row, column=1, value="TIN inicial:").font = BOLD
ws3.cell(row=current_row, column=2,
         value=f'=IFERROR(INDEX(D{data_first}:D{data_last},MATCH(MIN({range_cost}),{range_cost},0)),"")').number_format = "0.00%"
ws3.cell(row=current_row, column=2).fill = GREEN

# Conditional formatting: best (lowest) "Coste total + productos" en VERDE
ws3.conditional_formatting.add(
    range_cost,
    FormulaRule(formula=[f'AND(M{data_first}<>"",M{data_first}=MIN({range_cost}))'],
                fill=GREEN, font=Font(bold=True)))

# % ingresos: rojo si >35%, amarillo 30-35, verde <30
range_inc = f"N{data_first}:N{data_last}"
ws3.conditional_formatting.add(range_inc,
    CellIsRule(operator="greaterThan", formula=["0.35"], fill=RED))
ws3.conditional_formatting.add(range_inc,
    CellIsRule(operator="between", formula=["0.30","0.35"], fill=YELLOW))
ws3.conditional_formatting.add(range_inc,
    FormulaRule(formula=[f'AND(N{data_first}<>"",N{data_first}<0.30)'], fill=GREEN))

ws3.freeze_panes = "C5"


# =================================================================
# HOJA 4 — CHECKLIST DE VISITA
# =================================================================
ws4 = wb.create_sheet("4. Checklist visita")
set_widths(ws4, [6, 60, 10, 35])

title_row(ws4, 1, "✅ CHECKLIST a usar EN CADA VISITA al banco", 4)

checklist = [
    ("ANTES DE LA VISITA", None),
    ("",  "Llevar DNI/NIE de ambos titulares", None),
    ("",  "Llevar 3 últimas nóminas + contrato laboral", None),
    ("",  "Llevar últimas 2 declaraciones IRPF", None),
    ("",  "Llevar vida laboral actualizada", None),
    ("",  "Llevar extractos bancarios últimos 6 meses", None),
    ("",  "Llevar justificante ahorros (depósitos, fondos)", None),
    ("",  "Llevar nota simple del piso o ficha catastral", None),
    ("",  "Llevar tabla 'Productos vinculados' rellenada (Hoja 2)", None),

    ("DURANTE LA VISITA — TIPO DE INTERÉS", None),
    ("",  "Pedir simulación FIJA, MIXTA y VARIABLE (las tres)", None),
    ("",  "Anotar TIN inicial y TAE bonificada Y sin bonificar", None),
    ("",  "Si MIXTA: ¿cuántos años fijo? ¿qué diferencial después?", None),
    ("",  "Si VARIABLE: diferencial sobre Euribor", None),
    ("",  "¿Tipo bonificado APLICA YA o tras 12 meses?", None),

    ("BONIFICACIONES", None),
    ("",  "Pedir lista detallada de productos vinculados", None),
    ("",  "Coste anual EXACTO de cada uno (no 'gratis el primer año')", None),
    ("",  "Bonificación que da CADA producto por separado", None),
    ("",  "¿Qué pasa si cancelo un producto al año? ¿Sube el tipo?", None),
    ("",  "Pedir oferta SIN ningún producto vinculado (legal por Ley 5/2019)", None),

    ("COMISIONES", None),
    ("",  "Comisión apertura (objetivo: 0%)", None),
    ("",  "Comisión amortización parcial anticipada", None),
    ("",  "Comisión cancelación total / subrogación", None),
    ("",  "Comisión por novación (cambio fija→variable)", None),
    ("",  "Comisión por cambio de cuenta de domiciliación", None),
    ("",  "Comisión por reclamación de impago", None),

    ("DOCUMENTOS A SOLICITAR (gratis y vinculantes)", None),
    ("",  "FEIN (Ficha Europea de Información Normalizada)", None),
    ("",  "FiAE (Ficha de Advertencias Estandarizadas)", None),
    ("",  "Cuadro de amortización completo", None),
    ("",  "Simulación con cuotas a Euribor +2% y -1% (variable/mixta)", None),

    ("OTROS DETALLES", None),
    ("",  "¿Tasación incluida? Si no, ¿cuánto cuesta?", None),
    ("",  "¿Aceptan tasación externa propia?", None),
    ("",  "¿Cuántos meses para escriturar? (caducidad oferta)", None),
    ("",  "¿Acepto LTV >80%? ¿Cómo cambia el tipo?", None),
    ("",  "Edad máxima al vencimiento del préstamo", None),
    ("",  "¿Hay carencia disponible? (pagar solo intereses al inicio)", None),

    ("DESPUÉS — ANTES DE FIRMAR", None),
    ("",  "Comparar FEIN de TODOS los bancos (Hoja 3)", None),
    ("",  "Notario gratis para revisar 10 días antes (obligatorio por ley)", None),
    ("",  "Pedir nota simple actualizada de la finca (Registro Propiedad)", None),
    ("",  "Verificar deudas con la comunidad de propietarios", None),
    ("",  "Verificar ITE (Inspección Técnica del Edificio)", None),
    ("",  "Cédula de habitabilidad y certificado energético vigentes", None),
]

r = 3
for item in checklist:
    if item[1] is None:
        # section header
        c = ws4.cell(row=r, column=1, value="▼ " + item[0])
        c.font = H2; c.fill = GREY
        ws4.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    else:
        ws4.cell(row=r, column=1, value="☐").alignment = CENTER
        ws4.cell(row=r, column=2, value=item[1]).alignment = LEFT
        ws4.cell(row=r, column=3, value="").alignment = CENTER  # OK/NO
        ws4.cell(row=r, column=4, value="").alignment = LEFT    # nota
        for c_ in range(1, 5):
            ws4.cell(row=r, column=c_).border = BOX
    r += 1

# Header for OK/NO column
ws4.cell(row=2, column=3, value="OK?").font = BOLD
ws4.cell(row=2, column=4, value="Notas").font = BOLD

# =================================================================
# HOJA 5 — CLÁUSULAS A REVISAR EN LA FEIN
# =================================================================
ws5 = wb.create_sheet("5. Cláusulas FEIN")
set_widths(ws5, [35, 55, 15])

title_row(ws5, 1, "⚖️ CLÁUSULAS LEGALES A REVISAR EN LA FEIN antes de firmar", 3)

clausulas = [
    ("Cláusula", "Qué buscar / red flag", "Estado"),
    ("Cláusula suelo",
     "Tipo mínimo aplicable. Debería ser 0%. Si pone un valor > 0 → RECHAZAR",
     ""),
    ("Cláusula techo",
     "En variable/mixta es legal y te protege. Si la ofrecen sin contrapartida → bien",
     ""),
    ("Vencimiento anticipado",
     "Por impago: legalmente min. 12 cuotas o 3% capital (1ª mitad) / 7% (2ª mitad)",
     ""),
    ("Intereses de demora",
     "Máximo legal = interés remuneratorio + 3 puntos. Más alto → ilegal",
     ""),
    ("Comisión por reclamación de impago",
     "Tribunal Supremo la considera abusiva. Debería NO existir",
     ""),
    ("Permanencia / penalización por cancelar productos",
     "❗ Crítico: ¿qué penalización si cancelo seguro/alarma al año? Sube el TIN",
     ""),
    ("Vinculación a 1 año o vinculación permanente",
     "Mejor a 1 año (revisable cada año). Permanente = trampa si sube coste seguro",
     ""),
    ("Domiciliación obligatoria (no solo bonificada)",
     "Por Ley 5/2019 NO puede ser obligatoria. Si lo es → ilegal",
     ""),
    ("Garantías personales adicionales (avales)",
     "¿Te piden avalista? ¿Hipoteca sobre otros bienes? Suele ser señal de mal perfil",
     ""),
    ("Comisión por subrogación / cancelación parcial",
     "Variable: 0,15% (5 años) / 0,25% (5-15) / 0% después. Fija: 2% (10y)/1,5% (>10y)",
     ""),
    ("Comisión por cambio fija→variable",
     "Máx 0,15% primeros 3 años, luego 0%",
     ""),
    ("Gastos de constitución",
     "Por Ley 5/2019 los paga el BANCO (excepto tasación). Si te los cargan → ilegal",
     ""),
    ("Tipo aplicable durante revisión Euribor",
     "Variable: revisión semestral o anual. Anual te protege más",
     ""),
    ("Cuenta vinculada / mantenimiento",
     "Comisión cuenta corriente debería ser 0€ con la hipoteca activa",
     ""),
    ("Modalidad de cálculo intereses",
     "Año comercial 360 días (te perjudica) vs 365 (correcto). Pedir 365",
     ""),
]

r = 3
for col, val in enumerate(clausulas[0], 1):
    c = ws5.cell(row=r, column=col, value=val)
    c.font = H1; c.fill = BLUE; c.alignment = CENTER; c.border = BOX
ws5.row_dimensions[r].height = 28

for i, (a, b, c_) in enumerate(clausulas[1:]):
    r = 4 + i
    ws5.cell(row=r, column=1, value=a).font = BOLD
    ws5.cell(row=r, column=2, value=b).alignment = LEFT
    ws5.cell(row=r, column=3, value=c_).alignment = CENTER
    for col in range(1, 4):
        ws5.cell(row=r, column=col).border = BOX
    ws5.row_dimensions[r].height = 32


# =================================================================
# Guardar
# =================================================================
out = "comparador_hipotecas.xlsx"
wb.save(out)
print(f"✅ Generado: {out}")
print("   Hojas:")
for s in wb.sheetnames:
    print(f"     - {s}")
