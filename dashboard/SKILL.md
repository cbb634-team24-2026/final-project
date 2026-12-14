---
name: dashboard-ui-standards
description: UI/UX, variable naming, Plotly chart integration, and statistical formatting standards for the NHANES Streamlit dashboard (`dashboard/app.py`). Apply whenever adding or modifying dashboard tabs, charts, tables, or KPI cards.
---

# NHANES Dashboard UI & Data Presentation Standards

## 1. Architecture & Testing Guardrails
- **Strict HTTP-only frontend**: `dashboard/app.py` must fetch all data exclusively via `request_api(...)`. Never import `api`, `importlib`, or `clustering`, and never call `read_csv`, `open`, `read_text`, or `read_bytes` inside `dashboard/app.py` (`test_http_only_architecture` enforces this via AST inspection).
- **Language consistency**: Keep all user-facing labels, titles, captions, tooltips, and table headers in clean, concise English.

## 2. Variable Naming Hierarchy
Never expose raw NHANES variable codes (e.g., `PAD820`, `RIDEXPRG`, `INDFMPIR`) as standalone labels on charts or controls. Follow this three-tier rule:
1. **Chart axes, filter widgets, KPI cards, and section headers**: Use human-readable labels only (e.g., `Sedentary minutes/day`, `Income-to-poverty ratio`).
2. **Statistical tables (`Mechanism Tests`, `Regression Results`, `Table 1`, `Variable Dictionary`)**: Always format as **`Meaningful Name (CODE)`** (e.g., `Income-to-poverty ratio (INDFMPIR)`).
3. **Chart hover tooltips**: Put the full human-readable name on line 1, and `Variable: <CODE>` in muted gray text on line 2.

## 3. Native Web Chart Integration (Eliminate "Embedded Software" Feel)
Every Plotly figure rendered in `dashboard/app.py` must blend seamlessly into the page cards:
- **Hide the floating toolbar**: Always render charts with `config={"displayModeBar": False}` (only expose `toImage` if a chart explicitly requires export).
- **Prevent scroll hijacking**: Set `xaxis_fixedrange=True` and `yaxis_fixedrange=True` on bar charts, forest plots, heatmaps, histograms, and Sankey/Treemap diagrams so mouse-wheel scrolling moves the page smoothly instead of zooming plots.
- **Transparent backgrounds**: Set `paper_bgcolor="rgba(0,0,0,0)"` and `plot_bgcolor="rgba(0,0,0,0)"` in `style_chart()` so figures inherit the container card background.
- **Clean web-native tooltips**: Style `hoverlabel` with a white background (`bgcolor="#FFFFFF"`), thin border (`bordercolor="#E2E8F0"`), and dark slate text (`font=dict(color="#1E293B", size=12)`).

## 4. Numerical & Scientific Notation Formatting
Format all displayed numbers consistently through shared frontend helper functions:
- **`p`-values and BH `q`-values**:
  - `p < 0.001`: Format in 2-significant-figure scientific notation (e.g., `8.5e-20`); never display `0.000` or `0.000000`.
  - `0.001 <= p < 0.01`: Format to 3 decimal places (e.g., `0.004`).
  - `p >= 0.01`: Format to 2 decimal places (e.g., `0.32`), avoiding trailing zeros like `0.318000`.
- **Counts and sample sizes (`N`)**: Format integers with comma thousands separators (e.g., `6,064`, `213,983`).
- **Effect sizes & 95% CIs**: Format to 2 decimal places and display combined as `1.45 (1.12–1.88)` in summary tables/cards.
- **Percentages**: Format to 1 decimal place (e.g., `77.0%`).

## 5. Visual Hierarchy & Card Layout
- **Conclusion-driven titles**: Pair every analytical chart with a takeaway subtitle summarizing the key finding (e.g., *"Structural questionnaire skips account for >90% of missing records in occupation and pregnancy modules"*), rather than leaving a purely descriptive title.
- **Significance highlighting in tables**: In hypothesis-testing tables, visually distinguish significant rows (`BH q < 0.05` or `p < 0.05`) with subtle row tinting or a `Significant` status badge so key findings stand out immediately.
- **Consistent card grid**: Wrap charts and tables in `st.container(border=True)` matching the top KPI cards, and keep side-by-side columns aligned in height.