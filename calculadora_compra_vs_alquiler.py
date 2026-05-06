#!/usr/bin/env python3
"""
Calculadora: ¿Comprar o Alquilar en Barcelona?
Compara el coste real de comprar (hipoteca + gastos) vs alquilar,
incluyendo coste de oportunidad, revalorización y evolución temporal.
"""

# ============================================================
# PARÁMETROS — Modifica estos valores según tu caso
# ============================================================

PRECIO_VIVIENDA = 350_000        # Precio de compra (€)
ENTRADA_PORCENTAJE = 20          # % de entrada sobre el precio
TIPO_INTERES_ANUAL = 2.5         # Tipo de interés fijo anual (%)
PLAZO_ANOS = 25                  # Plazo de la hipoteca (años)

ALQUILER_MENSUAL = 1_400         # Alquiler equivalente actual (€/mes)
SUBIDA_ALQUILER_ANUAL = 3.0      # Subida anual estimada del alquiler (%)

COMUNIDAD_MENSUAL = 80           # Gastos de comunidad (€/mes)
IBI_ANUAL = 900                  # Impuesto de Bienes Inmuebles (€/año)
SEGURO_HOGAR_ANUAL = 350         # Seguro de hogar (€/año)
MANTENIMIENTO_PORCENTAJE = 1.0   # Mantenimiento anual (% del valor)

GASTOS_COMPRA_PORCENTAJE = 10.5  # Gastos de compra: ITP, notaría, registro, gestoría (%)
REFORMA_INICIAL = 30_000         # Gastos de reforma inicial (€)

REVALORIZACION_ANUAL = 2.0       # Revalorización estimada de la vivienda (%)
RENTABILIDAD_INVERSION = 7.0     # Rentabilidad alternativa si inviertes la entrada (%)

# ============================================================
# CÁLCULOS
# ============================================================

def cuota_hipotecaria(capital, tipo_anual, plazo_anos):
    """Cuota mensual de una hipoteca (sistema francés)."""
    r = tipo_anual / 100 / 12
    n = plazo_anos * 12
    if r == 0:
        return capital / n
    return capital * r * (1 + r) ** n / ((1 + r) ** n - 1)


def amortizacion_mes(capital_pendiente, tipo_anual):
    """Devuelve (intereses, amortización) de un mes dado el capital pendiente."""
    r = tipo_anual / 100 / 12
    intereses = capital_pendiente * r
    return intereses


def main():
    entrada = PRECIO_VIVIENDA * ENTRADA_PORCENTAJE / 100
    gastos_compra = PRECIO_VIVIENDA * GASTOS_COMPRA_PORCENTAJE / 100
    capital_hipoteca = PRECIO_VIVIENDA - entrada
    desembolso_inicial = entrada + gastos_compra + REFORMA_INICIAL

    cuota = cuota_hipotecaria(capital_hipoteca, TIPO_INTERES_ANUAL, PLAZO_ANOS)

    print("=" * 65)
    print("   CALCULADORA COMPRA vs ALQUILER — Barcelona")
    print("=" * 65)
    print()
    print(f"  Precio vivienda:       {PRECIO_VIVIENDA:>12,.0f} €")
    print(f"  Entrada ({ENTRADA_PORCENTAJE}%):         {entrada:>12,.0f} €")
    print(f"  Gastos de compra:      {gastos_compra:>12,.0f} €")
    print(f"  Reforma inicial:       {REFORMA_INICIAL:>12,.0f} €")
    print(f"  Desembolso inicial:    {desembolso_inicial:>12,.0f} €")
    print(f"  Capital hipoteca:      {capital_hipoteca:>12,.0f} €")
    print(f"  Cuota mensual:         {cuota:>12,.2f} €")
    print(f"  Plazo:                 {PLAZO_ANOS:>9} años")
    print(f"  Tipo de interés:       {TIPO_INTERES_ANUAL:>11.2f} %")
    print()

    # Coste mensual propietario (primer mes)
    mantenimiento_mensual = PRECIO_VIVIENDA * MANTENIMIENTO_PORCENTAJE / 100 / 12
    coste_propietario_m1 = (
        cuota + COMUNIDAD_MENSUAL + IBI_ANUAL / 12
        + SEGURO_HOGAR_ANUAL / 12 + mantenimiento_mensual
    )

    print("─" * 65)
    print("  COSTE MENSUAL COMO PROPIETARIO (mes 1)")
    print("─" * 65)
    print(f"    Cuota hipoteca:      {cuota:>12,.2f} €")
    print(f"    Comunidad:           {COMUNIDAD_MENSUAL:>12,.2f} €")
    print(f"    IBI (mensualizado):  {IBI_ANUAL / 12:>12,.2f} €")
    print(f"    Seguro hogar:        {SEGURO_HOGAR_ANUAL / 12:>12,.2f} €")
    print(f"    Mantenimiento:       {mantenimiento_mensual:>12,.2f} €")
    print(f"    ───────────────────────────────────────")
    print(f"    TOTAL PROPIETARIO:   {coste_propietario_m1:>12,.2f} €/mes")
    print(f"    ALQUILER EQUIV.:     {ALQUILER_MENSUAL:>12,.2f} €/mes")
    print()

    diferencia = coste_propietario_m1 - ALQUILER_MENSUAL
    if diferencia > 0:
        print(f"    ⚠️  Comprar cuesta {diferencia:,.2f} €/mes MÁS que alquilar (mes 1)")
    else:
        print(f"    ✅ Comprar cuesta {abs(diferencia):,.2f} €/mes MENOS que alquilar (mes 1)")
    print()

    # Simulación a lo largo del tiempo
    print("─" * 65)
    print("  EVOLUCIÓN A 5, 10, 15, 20 y 25 AÑOS")
    print("─" * 65)
    print(f"  {'Año':>4} │ {'Coste Prop.':>12} │ {'Coste Alq.':>12} │ {'Patrimonio':>12} │ {'Patrim.Alq':>12}")
    print(f"  {'':─>4}─┼─{'':─>12}─┼─{'':─>12}─┼─{'':─>12}─┼─{'':─>12}")

    capital_pendiente = capital_hipoteca
    total_pagado_compra = desembolso_inicial
    total_pagado_alquiler = 0.0
    valor_vivienda = PRECIO_VIVIENDA
    alquiler_actual = ALQUILER_MENSUAL

    # Patrimonio del inquilino: invierte la entrada + gastos con rentabilidad alternativa
    patrimonio_inquilino = desembolso_inicial
    r_inv_mensual = RENTABILIDAD_INVERSION / 100 / 12

    hitos = {5, 10, 15, 20, 25, PLAZO_ANOS}

    for ano in range(1, PLAZO_ANOS + 1):
        for mes in range(12):
            # Revalorizar vivienda mensualmente (consistente con Excel)
            valor_vivienda *= (1 + REVALORIZACION_ANUAL / 100 / 12)

            # Propietario
            r = TIPO_INTERES_ANUAL / 100 / 12
            intereses_mes = capital_pendiente * r
            amort_mes = cuota - intereses_mes
            capital_pendiente -= amort_mes
            mantenimiento_mes = valor_vivienda * MANTENIMIENTO_PORCENTAJE / 100 / 12
            coste_prop_mes = cuota + COMUNIDAD_MENSUAL + IBI_ANUAL / 12 + SEGURO_HOGAR_ANUAL / 12 + mantenimiento_mes
            total_pagado_compra += coste_prop_mes

            # Inquilino
            total_pagado_alquiler += alquiler_actual
            ahorro_mes = coste_prop_mes - alquiler_actual
            patrimonio_inquilino *= (1 + r_inv_mensual)
            patrimonio_inquilino += ahorro_mes

        # Fin de año: subir alquiler
        alquiler_actual *= (1 + SUBIDA_ALQUILER_ANUAL / 100)

        # Patrimonio propietario = valor vivienda - capital pendiente
        patrimonio_propietario = valor_vivienda - max(capital_pendiente, 0)

        if ano in hitos:
            print(f"  {ano:>4} │ {total_pagado_compra:>12,.0f} │ {total_pagado_alquiler:>12,.0f} │ {patrimonio_propietario:>12,.0f} │ {patrimonio_inquilino:>12,.0f}")

    print()
    print("─" * 65)
    print("  RESUMEN FINAL")
    print("─" * 65)
    print(f"  Total pagado comprando:      {total_pagado_compra:>12,.0f} €")
    print(f"  Total pagado alquilando:     {total_pagado_alquiler:>12,.0f} €")
    print(f"  Valor vivienda final:        {valor_vivienda:>12,.0f} €")
    print(f"  Patrimonio propietario:      {patrimonio_propietario:>12,.0f} €")
    print(f"  Patrimonio inquilino:        {patrimonio_inquilino:>12,.0f} €")
    print()
    if patrimonio_propietario > patrimonio_inquilino:
        print(f"  ✅ COMPRAR genera {patrimonio_propietario - patrimonio_inquilino:,.0f} € MÁS de patrimonio")
    else:
        print(f"  ⚠️  ALQUILAR + INVERTIR genera {patrimonio_inquilino - patrimonio_propietario:,.0f} € MÁS de patrimonio")

    print()
    print("  Nota: Esta es una estimación simplificada. Consulta con un")
    print("  asesor financiero antes de tomar decisiones importantes.")
    print("=" * 65)


if __name__ == "__main__":
    main()
