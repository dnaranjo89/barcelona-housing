# Barcelona Housing Price Data Sources - Complete Analysis

## 🔍 Source Tracing: Where Does the Data Come From?

### GitHub lucaabdu/housepricesbcn - Source Analysis

The repository contains an **R scraper** (`Script per grafico.R`) that:

```r
# Key URL the script queries:
url <- "https://opendata-ajuntament.barcelona.cat/data/es/dataset/est-mercat-immobiliari-compravenda-preu-total"
```

**Original Data Source:** Barcelona City Council Statistics Office (Ajuntament de Barcelona)
- Dataset ID: `est-mercat-immobiliari-compravenda-preu-total`
- Data Type: **Transacted sale prices** (not asking prices)
- Granularity: Quarterly data by neighborhood (barri)
- **Status:** This specific dataset URL appears to have been **deprecated/reorganized**

The R script downloads yearly CSV files from the Open Data portal and combines them into a single dataset with columns:
- `Any` (Year), `Trimestre` (Quarter)
- `Codi_Districte`, `Nom_Districte` (District code/name)
- `Codi_Barri`, `Nom_Barri` (Neighborhood code/name)
- `Preu_mitja_habitatge` (Price metric type)
- `Valor` (Value in €/m² or total €)

---

## 📊 Complete Source Inventory

### 1. Open Data BCN - habitatges-2na-ma (Asking Prices)
**URL:** https://opendata-ajuntament.barcelona.cat/data/en/dataset/habitatges-2na-ma

| Attribute | Value |
|-----------|-------|
| **Coverage** | 2009-2015 |
| **Granularity** | 73 neighborhoods (barris) |
| **Data Type** | **Asking prices** (€/m²) from Idealista.com |
| **Format** | CSV, CKAN API |
| **Status** | ⚠️ SERIE_INTERROMPUDA (Discontinued) |

**Sample Data (2015):**
| Barri | €/m² |
|-------|------|
| la Dreta de l'Eixample | 4,961 |
| Pedralbes | 5,436 |
| el Raval | 2,775 |

---

### 2. Open Data BCN - est-mercat-immobiliari-compravenda (Transacted Prices)
**Original URL:** `est-mercat-immobiliari-compravenda-preu-total` (reorganized)

| Attribute | Value |
|-----------|-------|
| **Coverage** | 2007-2022+ (quarterly) |
| **Granularity** | 73 neighborhoods + 10 districts |
| **Data Type** | **Actual sale prices** (€/m² + total €) |
| **Metrics** | New housing, Used housing, Total |
| **Status** | 🟡 Dataset reorganized, access via Statistics portal |

**This is the source for the GitHub dataset!**

---

### 3. GitHub: lucaabdu/housepricesbcn (Pre-scraped Data)
**URL:** https://github.com/lucaabdu/housepricesbcn

| Attribute | Value |
|-----------|-------|
| **Coverage** | 2019-2022 (quarterly) |
| **Granularity** | 73 neighborhoods + 10 districts |
| **Data Type** | Transacted prices (€/m² & total €) |
| **Source** | Open Data BCN (scraped) |
| **Format** | CSV ready to use |

**Available Metrics:**
- `Total. Euros/m2 construït` - Price per built m²
- `Total. Milers d'euros` - Total price (thousands €)
- `Nou. Euros/m2 construït` - New housing price/m²
- `Usat. Euros/m2 construït` - Used housing price/m²

---

### 4. Open Data BCN - Cadastral Values (Official Appraisals)
**Dataset:** `est-cadastre-habitatges-valor-cadastral`

| Attribute | Value |
|-----------|-------|
| **Coverage** | 2021-2025 (annual) |
| **Granularity** | Neighborhoods |
| **Data Type** | Cadastral values (official tax assessment) |
| **Status** | 🟢 Active, updated annually |

---

### 5. Idealista Press Room (Asking Prices - Current)
**URL:** https://www.idealista.com/sala-de-prensa/informes-precio-vivienda/

| Attribute | Value |
|-----------|-------|
| **Coverage** | 2006-2026 (ongoing) |
| **Granularity** | Districts + some neighborhoods |
| **Data Type** | Asking prices (€/m²) |
| **Format** | HTML (scraping needed) |

---

### 6. Tinsa IMIE (Appraised Values)
**URL:** https://www.tinsa.es/precio-vivienda/catalunya/barcelona/

| Attribute | Value |
|-----------|-------|
| **Coverage** | 2001-present |
| **Granularity** | Districts only |
| **Data Type** | Appraised values |
| **Format** | PDF reports |

---

### 7. O-HB Observatori de l'Habitatge
**URL:** https://www.habitatge.barcelona/es/plaviure/vivienda-en-datos

| Attribute | Value |
|-----------|-------|
| **Coverage** | Various |
| **Granularity** | Metropolitan area |
| **Data Type** | Sales + rentals |
| **Format** | Interactive dashboard |

---

## 📈 Data Type Comparison

| Source | Price Type | What It Measures |
|--------|-----------|------------------|
| **Idealista/habitatges-2na-ma** | Asking | What sellers want |
| **est-mercat-immobiliari** | Transacted | What buyers actually paid |
| **Cadastral** | Official | Tax assessment value |
| **Tinsa** | Appraised | Professional valuation |

**Key Insight:** Asking prices are typically 5-15% higher than transacted prices.

---

## 🏆 RECOMMENDED STRATEGY

### For Most Accurate Analysis: Combine Sources

| Period | Source | Price Type | Granularity |
|--------|--------|-----------|-------------|
| 2007-2011 | h2mave-totalt4b | Transacted | Neighborhood |
| 2009-2015 | habitatges-2na-ma | Asking | Neighborhood |
| 2019-2022 | **GitHub housepricesbcn** ✅ | Transacted | Neighborhood |
| 2021-2025 | est-cadastre-habitatges | Cadastral | Neighborhood |
| 2023-2026 | Idealista (scrape) | Asking | District |

### Best Ready-to-Use Option:
**→ GitHub housepricesbcn** (`bcn_house_prices_2019_2022.csv`)
- ✅ Quarterly transacted prices (most accurate)
- ✅ 73 neighborhoods
- ✅ Both €/m² and total prices
- ✅ New vs Used housing breakdown

### To Extend the GitHub Dataset (2023+):
Adapt the R scraper to query updated Open Data BCN endpoints or scrape Idealista.

---

## 🔧 R Scraper Code (from GitHub repo)

```r
library(httr)
library(rvest)
library(plyr)
library(zoo)

url <- "https://opendata-ajuntament.barcelona.cat/data/es/dataset/est-mercat-immobiliari-compravenda-preu-total"
website <- GET(url)

years <- 4  # Number of years to fetch

link_list <- list()
for(i in 0:(years-1)) {
    link_list[i+1] <- html_nodes(content(website), 
        xpath = paste0('//*[@id="series-',i,'"]/div/li/div/ul/li[1]/a')) %>% 
        html_attr("href")
}

bcn_house_prices <- lapply(link_list, read.csv) %>% 
    do.call(rbind.fill, .) %>% 
    mutate(Date = as.Date(as.yearqtr(paste0(Trimestre,"-",Any), format = "%q-%Y")))

write.csv(bcn_house_prices, 'bcn_house_prices.csv')
```

**Note:** The original URL may need updating as Open Data BCN reorganizes datasets.


---

## 🆕 Multi-Indicator Build (build_data.py)

Run `python3 build_data.py` to rebuild `datasets.json`. It now ships **4 neighborhood-level indicators**:

| Indicator | Source | Coverage | Granularity | Type |
|-----------|--------|----------|-------------|------|
| **Transacted price (€/m²)** | github.com/lucaabdu/housepricesbcn → Open Data BCN `est-mercat-immobiliari-compravenda-preu-mitja-trimestral` | 2019-Q1 → 2025-Q4 | quarterly · 73 barris | actual sale prices (with district/city-trend fill for 2023-2025) |
| **Asking price — Idealista (€/m²)** | Open Data BCN [`habitatges-2na-ma`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/habitatges-2na-ma) | 2009 → 2015 (annual) | 73 barris | Idealista listing prices, processed by Ajuntament |
| **Cadastral unit value (€/m²)** | Open Data BCN [`est-cadastre-habitatges-valor-cadastral`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/est-cadastre-habitatges-valor-cadastral) | 2018 → 2026 (annual) | 73 barris | official tax-assessment value (avg of census-section unit values) |
| **Residential sales count** | Open Data BCN [`notaris_compravendes_trans_tip_us`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/notaris_compravendes_trans_tip_us) | 2012 → 2026 (annual) | 73 barris | annual sum of monthly residential transactions per barri |

All Open Data BCN sources are **CC-BY 4.0**. Raw downloaded CSVs are cached in `raw_data/` (gitignore-able). Source metadata is embedded in `datasets.json → sources[]` and rendered in the UI footer.

### Why multiple indicators?
- **Asking ≠ transacted ≠ cadastral.** Mixing them on a single time-axis is misleading; the UI now lets you switch between them, each with its own time slider and color scale (5th–95th percentile auto-fit).
- **Cadastral** is the only series at neighborhood granularity that extends beyond 2025 (2026 already published).
- **Transaction counts** are a complementary *volume* signal — useful for spotting cooling/heating markets independently of price.


---

## 🏘️ La Sagrera Deep-Dive (sagrera.html)

`build_sagrera.py` produces `sagrera_history.json`, agregando **8 series** para el barri 61 (Sant Andreu, Codi 61):

| Serie | Fuente | Cobertura | Tipo |
|---|---|---|---|
| `asking_actual` | Open Data BCN [`habitatges-2na-ma`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/habitatges-2na-ma) | 2009-2015 anual | anuncios Idealista €/m² |
| `asking_derived_annual` | Open Data BCN [`h2mave-totalt1b`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/h2mave-totalt1b) | 2007-2011 anual | índice base 2008=100, anclado en 2010=3 227 €/m² |
| `asking_derived_semestral` | Open Data BCN [`h2mave-semestralt1b`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/h2mave-semestralt1b) | 2007-2012 semestral | mismo método |
| `transacted` | Open Data BCN compravenda + housepricesbcn | 2019-Q1 → 2024-Q4 trimestral | escriturado €/m² |
| `cadastral` | [`est-cadastre-habitatges-valor-cadastral`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/est-cadastre-habitatges-valor-cadastral) | 2018-2026 anual | tasación catastral €/m² |
| `transactions_count` | [`notaris_compravendes_trans_tip_us`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/notaris_compravendes_trans_tip_us) | 2012-2026 anual | nº operaciones residenciales |
| `m2_residencial` | [`notaris_compravendes_trans_tip_us_sup`](https://opendata-ajuntament.barcelona.cat/data/en/dataset/notaris_compravendes_trans_tip_us_sup) | 2012-2026 anual | m² escriturados (residencial) |
| `tinsa_sant_andreu` | [Tinsa IMIE Sant Andreu](https://www.tinsa.es/precio-vivienda/catalunya/barcelona/barcelona/sant-andreu/) | 2001-Q1 → 2026-Q1 trimestral (101 pts) | tasaciones €/m² · **proxy distrito** (one-off scrape de HTML público) |

### Fuentes evaluadas y descartadas

- **Idealista API oficial**: requiere alta de credenciales. Si proporcionas tokens, podemos consultar listings históricos puntuales.
- **Trovimap**: SPA Angular con endpoint `/historical/stats` autenticado y CORS estricto. Sus términos prohíben scraping.
- **Fotocasa Índice de Vivienda**: HTML estático sólo expone el mes actual; el gráfico histórico se carga vía XHR no documentado.
- **Habitaclia / Pisos.com**: sus URLs de barri o devuelven 404 o redirigen a otra "La Sagrera" (Palau-solità). Necesitarían navegación con headless browser.
- **paezha/idealista18** (GitHub, Sci. Data 2024): paquete R con micro-listings 2018; útil para validación de un único corte mediante spatial-join contra `barris.geojson`.
- **INE IPV**, **Banco de España BDSI**, **MITMA**, **CIEN Notariado**, **Registradores**: sólo provincia/municipio, no llegan a barri.


## 🏠 Fotocasa — Índice de precio de vivienda (NUEVO)

Re-evaluación: el HTML público **sí incluye los datos históricos**, embebidos como variables JS con JSON codificado en base64. No requiere XHR.

URL pattern: `https://www.fotocasa.es/indice-precio-vivienda/barcelona-capital/<barri-slug>`

Variables decodificables en el HTML:
- `var ysd` — venta anual €/m² (3-12 puntos según barri, rango 2013-2025)
- `var msd` — venta mensual €/m² (últimos 13 meses, ventana móvil)
- `var yrd` — alquiler anual €/mes (3-7 puntos, 2018-2025)
- `var mrd` — alquiler mensual €/mes (últimos 13 meses)

Cobertura final tras `scrape_fotocasa.py`:

| Tipo | Periodos | Celdas | Comentario |
|---|---|---|---|
| `fotocasa_sale_annual`   | 12 (2013-2025) | 453 | 66 barris reales + 7 con proxy distrito |
| `fotocasa_sale_monthly`  | 14 (2025-04 → 2026-05) | 948 | rolling 13m |
| `fotocasa_rent_annual`   | 7 (2018-2025) | 386 | |
| `fotocasa_rent_monthly`  | 14 (2025-04 → 2026-05) | 949 | rolling 13m |

**Verificación:** se extrae el `<title>` de la página; si Fotocasa no reconoce el slug devuelve un fallback de ciudad sin nombre de barri en el título — descartamos esos. Los 7 barris sin página propia caen al `district-<slug>` (Ciutat Vella, Sants-Montjuïc×2, Sarrià-Sant Gervasi×3, Horta-Guinardó, Sant Andreu): **`level: 'district'`** para que el front muestre un aviso ⚠.

Barris con proxy de distrito (UI muestra "⚠ distrito"):
- Sant Pere, Santa Caterina i la Ribera (→ Ciutat Vella)
- el Poble-sec (→ Sants-Montjuïc)
- la Marina de Port (→ Sants-Montjuïc)
- Vallvidrera, el Tibidabo i les Planes (→ Sarrià-Sant Gervasi)
- Sant Gervasi - la Bonanova (→ Sarrià-Sant Gervasi)
- el Putxet i el Farró (→ Sarrià-Sant Gervasi)
- Montbau (→ Horta-Guinardó)

License/ToS: datos públicos sin login, citados con atribución (no comerciales).
