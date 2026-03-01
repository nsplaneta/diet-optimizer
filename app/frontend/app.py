import streamlit as st
import requests
import pandas as pd

from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter

API = "https://diet-optimizer-production.up.railway.app"

DAY_TYPES = ["training", "rest"]

# Hidden constant (never shown)
GRAM_STEP = 0.01

# Shake preset (IDs are stable even if names change)
SHAKE_LATTE_ID = 1
SHAKE_WHEY_CHOC_ID = 6
SHAKE_WHEY_NATURAL_ID = 14
SHAKE_AVENA_ID = 3
SHAKE_C_RICE_ID = 2
SHAKE_MANDORLE_ID = 5


# -------------------------
# Page config + styling
# -------------------------
st.set_page_config(page_title="Diet Optimizer", layout="centered")

st.markdown(
    """
    <style>
      .block-container { padding-top: 1.2rem; padding-bottom: 2.0rem; max-width: 980px; }
      h1 { margin-bottom: 0.6rem; }
      .muted { opacity: 0.78; font-size: 0.9rem; }

      .card {
        border: 1px solid rgba(255,255,255,0.12);
        border-radius: 14px;
        padding: 12px 14px;
        background: rgba(255,255,255,0.03);
      }
      .card-title { font-weight: 700; margin-bottom: 4px; }

      .chip {
        display:inline-block;
        padding: 2px 10px;
        border-radius: 999px;
        border: 1px solid rgba(255,255,255,0.14);
        background: rgba(255,255,255,0.04);
        font-size: 12px;
        margin-right: 6px;
        opacity: 0.9;
      }

      button[kind="primary"], button[kind="secondary"] { padding: 0.6rem 0.95rem; }

      /* compact macro cards (Optimize + Saved) */
      .cardwrap { padding: 5px; }
      .macro-compact { padding: 10px !important; border-radius: 12px !important; }
      .macro-compact .t { font-size: 12px !important; margin-bottom: 4px !important; }
      .macro-compact .v { font-size: 18px !important; line-height: 1.1 !important; }
      .macro-compact .d { margin-top: 6px !important; font-size: 11px !important; }

      /* small spacer helper */
      .spacer-5 { height: 5px; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Diet Optimizer")


# -------------------------
# API helpers
# -------------------------
def api_get(path: str):
    r = requests.get(f"{API}{path}", timeout=25)
    r.raise_for_status()
    return r.json()


def api_post(path: str, payload=None, timeout=60):
    return requests.post(f"{API}{path}", json=payload, timeout=timeout)


def api_put(path: str, payload=None, timeout=60):
    return requests.put(f"{API}{path}", json=payload, timeout=timeout)


def api_delete(path: str, timeout=60):
    return requests.delete(f"{API}{path}", timeout=timeout)


def get_ingredients():
    return api_get("/ingredients")


def get_meals():
    return api_get("/meals")


def get_meal(meal_id: int):
    return api_get(f"/meals/{meal_id}")


def get_optimized_meals():
    return api_get("/optimized-meals")


def get_optimized_meal(opt_id: int):
    return api_get(f"/optimized-meals/{opt_id}")


# -------------------------
# Utils
# -------------------------
def _norm_name(x: str) -> str:
    return (x or "").strip()


def _fmt(x: float, nd: int = 1) -> str:
    try:
        return f"{float(x):.{nd}f}"
    except Exception:
        return str(x)


def _pct(actual: float, target: float) -> float:
    if abs(target) < 1e-9:
        return 0.0
    return (actual - target) / target * 100.0


def _class_color(metric: str, abs_pct: float) -> str:
    thresholds = {
        "kcal": (5.0, 10.0),
        "protein": (10.0, 15.0),
        "carbs": (15.0, 20.0),
        "fat": (10.0, 15.0),
    }
    green, yellow = thresholds[metric]
    if abs_pct <= green:
        return "green"
    if abs_pct <= yellow:
        return "yellow"
    return "red"


def _macro_card_html_compact(title: str, actual: float, target: float, unit: str, metric_key: str) -> str:
    diff = actual - target
    pct = _pct(actual, target)
    abs_pct = abs(pct)
    color = _class_color(metric_key, abs_pct)

    styles = {
        "green": "background:#0f2e1f;border:1px solid #1f7a3a;color:#c7f7d4;",
        "yellow": "background:#2e2a0f;border:1px solid #b59b1b;color:#fff1b8;",
        "red": "background:#2e1414;border:1px solid #b54a4a;color:#ffd0d0;",
    }

    sign = "+" if diff >= 0 else ""
    signp = "+" if pct >= 0 else ""

    return f"""
    <div class="macro-compact" style="{styles[color]}">
      <div class="t" style="opacity:0.92;">{title}</div>
      <div class="v" style="font-weight:800;">
        {_fmt(actual)} {unit}
        <span style="opacity:0.75;font-weight:700;"> / {_fmt(target)} {unit}</span>
      </div>
      <div class="d" style="opacity:0.95;">
        Diff: <b>{sign}{_fmt(diff)} {unit}</b> &nbsp;|&nbsp; <b>{signp}{_fmt(pct)}%</b>
      </div>
    </div>
    """


def _extract_targets(meal: dict) -> dict:
    t = meal.get("targets") or {}
    return {
        "kcal": float(t.get("kcal", meal.get("target_kcal", 0.0)) or 0.0),
        "protein": float(t.get("protein", meal.get("target_protein", 0.0)) or 0.0),
        "carbs": float(t.get("carbs", meal.get("target_carbs", 0.0)) or 0.0),
        "fat": float(t.get("fat", meal.get("target_fat", 0.0)) or 0.0),
    }


def _labels_no_id(rows: list[dict]) -> dict:
    counts = {}
    label_to_id = {}
    for r in rows:
        name = str(r.get("name", "")).strip()
        dt = str(r.get("day_type", "training")).strip().lower()
        base = f"{name} · {dt}"
        counts.setdefault(base, 0)
        counts[base] += 1
        label = base if counts[base] == 1 else f"{base} ({counts[base]})"
        label_to_id[label] = int(r["id"])
    return label_to_id


def _selected_pos_indices(df: pd.DataFrame) -> list[int]:
    if df is None or df.empty or "Select" not in df.columns:
        return []
    sel = df["Select"].astype(bool)
    return [int(i) for i, v in enumerate(sel.tolist()) if v]


def _row_day_type(r: dict) -> str:
    dt = r.get("day_type")
    if dt is None:
        dt = r.get("base_day_type")
    if dt is None:
        dt = r.get("meal_day_type")
    return str(dt or "").strip().lower()


def build_home_export_xlsx(day_type: str) -> bytes:
    saved = get_optimized_meals()
    ings = get_ingredients()
    ing_by_name = {str(i.get("name", "")).strip(): i for i in ings}

    filtered = [r for r in saved if _row_day_type(r) == str(day_type).strip().lower()]
    filtered = sorted(filtered, key=lambda x: str(x.get("name", "")).lower())

    wb = Workbook()
    ws = wb.active
    ws.title = str(day_type).strip().lower()[:31]

    # -------------------------
    # DAY LABEL (TOP LEFT - BIG)
    # -------------------------
    label_text = "REST" if str(day_type).strip().lower() == "rest" else "TRAINING"

    day_label = ws.cell(row=1, column=1, value=label_text)
    day_label.font = Font(size=14, bold=True, color="000000")
    day_label.alignment = Alignment(horizontal="left", vertical="center")

    thin = Side(style="thin", color="9E9E9E")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    base_font = Font(size=11, color="333333")
    bold_font = Font(size=11, bold=True, color="333333")
    strong_font = Font(size=11, bold=True, color="000000")

    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", wrap_text=True)

    block_cols = [
        ("ingredient", 16),
        ("kcal", 10),
        ("proteine", 10),
        ("carbo", 10),
        ("grassi", 10),
        ("grammi", 10),
    ]
    block_width = len(block_cols)

    GAP_COLS = 1
    GAP_ROWS = 1

    def group_key(name: str) -> str:
        s = (name or "").strip()
        return s[:7]

    def write_cell(r, c, value, font=base_font, align=center, number_format=None):
        cell = ws.cell(row=r, column=c, value=value)
        cell.border = border
        cell.font = font
        cell.alignment = align
        if number_format:
            cell.number_format = number_format
        return cell

    def set_block_widths(start_c):
        for j, (_, w) in enumerate(block_cols):
            col_letter = get_column_letter(start_c + j)
            current = ws.column_dimensions[col_letter].width
            ws.column_dimensions[col_letter].width = max(current or 0, w)

    current_row = 2  # 👈 tables start from row 2 now
    current_key = None
    block_index_in_row = 0
    row_max_height = 0
    eps = 1e-9

    for r in filtered:
        opt_id = int(r["id"])
        nm = str(r.get("name", "")).strip()
        gk = group_key(nm)

        if current_key is None:
            current_key = gk
        elif gk != current_key:
            current_row += row_max_height + GAP_ROWS
            block_index_in_row = 0
            row_max_height = 0
            current_key = gk

        data = get_optimized_meal(opt_id)
        opt_name = str(data.get("name", nm)).strip()

        total_kcal = float(data.get("total_kcal", 0.0))
        total_protein = float(data.get("total_protein", 0.0))
        total_carbs = float(data.get("total_carbs", 0.0))
        total_fat = float(data.get("total_fat", 0.0))

        items = data.get("items", []) or []

        ing_rows = []
        for it in items:
            g = float(it.get("grams", 0.0))
            if abs(g) <= eps:
                continue

            ing_name = str(it.get("ingredient_name", "")).strip()
            ing_def = ing_by_name.get(ing_name, {})

            kcal_per_g = float(ing_def.get("kcal_per_g", 0.0) or 0.0)
            p_per_g = float(ing_def.get("protein_per_g", 0.0) or 0.0)
            c_per_g = float(ing_def.get("carbs_per_g", 0.0) or 0.0)
            f_per_g = float(ing_def.get("fat_per_g", 0.0) or 0.0)

            ing_rows.append(
                {
                    "ingredient": ing_name,
                    "kcal": kcal_per_g * g,
                    "proteine": p_per_g * g,
                    "carbo": c_per_g * g,
                    "grassi": f_per_g * g,
                    "grammi": g,
                }
            )

        ing_rows = sorted(ing_rows, key=lambda x: x["ingredient"].lower())

        start_c = 1 + block_index_in_row * (block_width + GAP_COLS)
        set_block_widths(start_c)

        r0 = current_row

        ws.merge_cells(start_row=r0, start_column=start_c,
                       end_row=r0, end_column=start_c + block_width - 1)
        title_cell = ws.cell(row=r0, column=start_c, value=opt_name)
        title_cell.font = bold_font
        title_cell.alignment = left
        for cc in range(start_c, start_c + block_width):
            ws.cell(row=r0, column=cc).border = border

        r1 = r0 + 1
        headers = [x[0] for x in block_cols]
        for j, h in enumerate(headers):
            write_cell(r1, start_c + j, h, font=bold_font)

        rr = r1 + 1
        for ing in ing_rows:
            write_cell(rr, start_c + 0, ing["ingredient"], font=strong_font, align=left)
            write_cell(rr, start_c + 1, round(ing["kcal"], 2), number_format="0.00")
            write_cell(rr, start_c + 2, round(ing["proteine"], 2), number_format="0.00")
            write_cell(rr, start_c + 3, round(ing["carbo"], 2), number_format="0.00")
            write_cell(rr, start_c + 4, round(ing["grassi"], 2), number_format="0.00")
            write_cell(rr, start_c + 5, round(ing["grammi"], 2), font=strong_font, number_format="0.00")
            rr += 1

        write_cell(rr, start_c + 0, "Tot", font=bold_font, align=left)
        write_cell(rr, start_c + 1, total_kcal, font=bold_font, number_format="0.00")
        write_cell(rr, start_c + 2, total_protein, font=bold_font, number_format="0.00")
        write_cell(rr, start_c + 3, total_carbs, font=bold_font, number_format="0.00")
        write_cell(rr, start_c + 4, total_fat, font=bold_font, number_format="0.00")
        write_cell(rr, start_c + 5, "", font=bold_font)
        rr += 1

        table_height = rr - r0
        row_max_height = max(row_max_height, table_height)
        block_index_in_row += 1

    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()

# -------------------------
# Navigation
# -------------------------
if "route" not in st.session_state:
    st.session_state["route"] = "Home"

nav = st.radio("", ["Home", "Ingredients", "Meals", "Optimize", "Saved"], horizontal=True)
st.session_state["route"] = nav
st.divider()


# -------------------------
# HOME
# -------------------------
def render_home():
    st.header("Optimized meals")

    day_choice = st.radio(
        "Day type",
        options=["training", "rest"],
        index=0,
        horizontal=True,
        key="home_day_choice",
    )

    c1, c2 = st.columns([1, 2])
    with c1:
        if st.button("Generate Excel", type="primary", use_container_width=True):
            try:
                st.session_state["home_export_bytes"] = build_home_export_xlsx(day_choice)
            except Exception as e:
                st.error(f"Export failed: {e}")
                st.session_state["home_export_bytes"] = None

    with c2:
        data_bytes = st.session_state.get("home_export_bytes")
        st.download_button(
            label="Download Excel",
            data=data_bytes if data_bytes else b"",
            file_name=f"optimized_meals_{day_choice}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            disabled=(data_bytes is None),
            use_container_width=True,
        )

    try:
        saved = get_optimized_meals()
    except Exception as e:
        st.error(f"Backend not reachable: {e}")
        return

    if not saved:
        st.info("No optimized meals saved yet. Create one in Optimize and save it.")
        return

    filtered = [r for r in saved if _row_day_type(r) == day_choice]
    if not filtered:
        st.info(f"No optimized meals for '{day_choice}' day.")
        return

    filtered = sorted(filtered, key=lambda x: str(x.get("name", "")).lower())

    eps = 1e-9
    for row in filtered:
        opt_id = int(row["id"])
        opt_name = str(row.get("name", f"Optimized #{opt_id}")).strip() or f"Optimized #{opt_id}"

        try:
            data = get_optimized_meal(opt_id)
        except Exception as e:
            with st.expander(opt_name, expanded=False):
                st.error(f"Failed to load details: {e}")
            continue

        items = data.get("items", []) or []

        used_rows = []
        excluded_rows = []
        for it in items:
            g = float(it.get("grams", 0.0))
            rr = {"ingredient": it.get("ingredient_name", ""), "grams": g}
            if abs(g) <= eps:
                excluded_rows.append(rr)
            else:
                used_rows.append(rr)

        with st.expander(opt_name, expanded=False):
            if used_rows:
                st.dataframe(
                    pd.DataFrame(used_rows).sort_values("ingredient", kind="stable"),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("No ingredients selected (all grams are 0).")

            if excluded_rows:
                with st.expander("Excluded ingredients", expanded=False):
                    st.dataframe(
                        pd.DataFrame(excluded_rows).sort_values("ingredient", kind="stable"),
                        use_container_width=True,
                        hide_index=True,
                    )


# -------------------------
# INGREDIENTS
# -------------------------
def render_ingredients():
    st.header("Ingredients")

    with st.expander("Add ingredient", expanded=True):
        with st.form("form_create_ingredient", clear_on_submit=True):
            name = st.text_input("Name")
            c1, c2 = st.columns(2)
            with c1:
                kcal_100 = st.number_input("kcal per 100g", min_value=0.0, value=0.0, step=0.1, format="%.2f")
                protein_100 = st.number_input(
                    "protein per 100g (g)", min_value=0.0, value=0.0, step=0.1, format="%.2f"
                )
            with c2:
                carbs_100 = st.number_input("carbs per 100g (g)", min_value=0.0, value=0.0, step=0.1, format="%.2f")
                fat_100 = st.number_input("fat per 100g (g)", min_value=0.0, value=0.0, step=0.1, format="%.2f")
            submitted = st.form_submit_button("Create")

        if submitted:
            payload = {
                "name": _norm_name(name),
                "kcal_per_g": float(kcal_100) / 100.0,
                "protein_per_g": float(protein_100) / 100.0,
                "carbs_per_g": float(carbs_100) / 100.0,
                "fat_per_g": float(fat_100) / 100.0,
            }
            r = api_post("/ingredients", payload=payload, timeout=25)
            if r.status_code >= 400:
                st.error(r.text)
            else:
                st.success("Ingredient created.")
                st.rerun()

    try:
        ings = get_ingredients()
    except Exception as e:
        st.error(f"Backend not reachable: {e}")
        return

    if not ings:
        st.info("No ingredients yet.")
        return

    ings_sorted = sorted(ings, key=lambda x: str(x.get("name", "")).lower())

    view_rows, id_list = [], []
    for r in ings_sorted:
        id_list.append(int(r["id"]))
        view_rows.append(
            {
                "Select": False,
                "name": str(r.get("name", "")).strip(),
                "kcal/100g": float(r.get("kcal_per_g", 0.0)) * 100.0,
                "protein/100g": float(r.get("protein_per_g", 0.0)) * 100.0,
                "carbs/100g": float(r.get("carbs_per_g", 0.0)) * 100.0,
                "fat/100g": float(r.get("fat_per_g", 0.0)) * 100.0,
            }
        )
    df_view = pd.DataFrame(view_rows).reset_index(drop=True)

    st.subheader("Ingredients list")

    edited = st.data_editor(
        df_view,
        use_container_width=True,
        hide_index=True,
        num_rows="fixed",
        column_config={
            "Select": st.column_config.CheckboxColumn(""),
            "name": st.column_config.TextColumn("name"),
            "kcal/100g": st.column_config.NumberColumn("kcal/100g", step=0.1, format="%.2f"),
            "protein/100g": st.column_config.NumberColumn("protein/100g", step=0.1, format="%.2f"),
            "carbs/100g": st.column_config.NumberColumn("carbs/100g", step=0.1, format="%.2f"),
            "fat/100g": st.column_config.NumberColumn("fat/100g", step=0.1, format="%.2f"),
        },
        key="ingredients_editor",
    )

    b1, b2 = st.columns(2)

    with b1:
        if st.button("Save changes", type="primary", use_container_width=True):
            changed_pos = []
            for i in range(len(df_view)):
                old_row = df_view.iloc[i]
                new_row = edited.iloc[i]
                if (
                    str(old_row["name"]) != str(new_row["name"])
                    or abs(float(old_row["kcal/100g"]) - float(new_row["kcal/100g"])) > 1e-9
                    or abs(float(old_row["protein/100g"]) - float(new_row["protein/100g"])) > 1e-9
                    or abs(float(old_row["carbs/100g"]) - float(new_row["carbs/100g"])) > 1e-9
                    or abs(float(old_row["fat/100g"]) - float(new_row["fat/100g"])) > 1e-9
                ):
                    changed_pos.append(i)

            if not changed_pos:
                st.info("No changes.")
            else:
                errors = 0
                for pos in changed_pos:
                    ing_id = id_list[pos]
                    r = edited.iloc[pos]
                    payload = {
                        "name": _norm_name(str(r["name"])),
                        "kcal_per_g": float(r["kcal/100g"]) / 100.0,
                        "protein_per_g": float(r["protein/100g"]) / 100.0,
                        "carbs_per_g": float(r["carbs/100g"]) / 100.0,
                        "fat_per_g": float(r["fat/100g"]) / 100.0,
                    }
                    rr = api_put(f"/ingredients/{ing_id}", payload=payload, timeout=30)
                    if rr.status_code >= 400:
                        errors += 1
                        st.error(rr.text)

                if errors == 0:
                    st.success(f"Saved ({len(changed_pos)} ingredient(s)).")
                    st.rerun()

    with b2:
        selected_pos = _selected_pos_indices(edited)
        selected_ids = [id_list[p] for p in selected_pos] if selected_pos else []

        if st.button("Delete selected", type="secondary", use_container_width=True, disabled=(len(selected_ids) == 0)):
            errors = 0
            for ing_id in selected_ids:
                rr = api_delete(f"/ingredients/{int(ing_id)}", timeout=30)
                if rr.status_code >= 400:
                    errors += 1
                    st.error(rr.text)

            if errors == 0:
                st.success(f"Deleted ({len(selected_ids)} ingredient(s)).")
                st.rerun()


# -------------------------
# MEALS
# -------------------------
def render_meals():
    st.header("Meals")

    with st.expander("Add meal", expanded=True):
        with st.form("form_create_meal", clear_on_submit=True):
            name = st.text_input("Meal name")
            day_type = st.selectbox("Day type", DAY_TYPES, index=0)

            c1, c2 = st.columns(2)
            with c1:
                tkcal = st.number_input("Target kcal", min_value=0.0, value=400.0, step=1.0, format="%.0f")
                tprot = st.number_input("Target protein (g)", min_value=0.0, value=30.0, step=0.5, format="%.1f")
            with c2:
                tcarb = st.number_input("Target carbs (g)", min_value=0.0, value=35.0, step=0.5, format="%.1f")
                tfat = st.number_input("Target fat (g)", min_value=0.0, value=12.0, step=0.5, format="%.1f")

            submitted = st.form_submit_button("Create")

        if submitted:
            payload = {
                "name": _norm_name(name),
                "day_type": str(day_type).strip().lower(),
                "target_kcal": float(tkcal),
                "target_protein": float(tprot),
                "target_carbs": float(tcarb),
                "target_fat": float(tfat),
            }
            r = api_post("/meals", payload=payload, timeout=30)
            if r.status_code >= 400:
                st.error(r.text)
            else:
                st.success("Meal created.")
                st.rerun()

    try:
        meals = get_meals()
    except Exception as e:
        st.error(f"Backend not reachable: {e}")
        return

    if not meals:
        st.info("No meals yet.")
        return

    meals_sorted = sorted(
        meals,
        key=lambda x: (str(x.get("day_type", "training")).lower(), str(x.get("name", "")).lower()),
    )

    view_rows, id_list = [], []
    for r in meals_sorted:
        id_list.append(int(r["id"]))
        t = r.get("targets") or {}
        tk = float(t.get("kcal", r.get("target_kcal", 0.0)) or 0.0)
        tp = float(t.get("protein", r.get("target_protein", 0.0)) or 0.0)
        tc = float(t.get("carbs", r.get("target_carbs", 0.0)) or 0.0)
        tf = float(t.get("fat", r.get("target_fat", 0.0)) or 0.0)
        view_rows.append(
            {
                "Select": False,
                "name": str(r.get("name", "")).strip(),
                "day_type": str(r.get("day_type", "training")).strip().lower(),
                "kcal": tk,
                "protein": tp,
                "carbs": tc,
                "fat": tf,
            }
        )

    df_view = pd.DataFrame(view_rows).reset_index(drop=True)

    st.subheader("Meals list")

    edited = st.data_editor(
        df_view,
        use_container_width=True,
        hide_index=True,
        num_rows="fixed",
        column_config={
            "Select": st.column_config.CheckboxColumn(""),
            "name": st.column_config.TextColumn("name"),
            "day_type": st.column_config.SelectboxColumn("day_type", options=DAY_TYPES),
            "kcal": st.column_config.NumberColumn("kcal", step=1.0, format="%.0f"),
            "protein": st.column_config.NumberColumn("protein", step=0.5, format="%.1f"),
            "carbs": st.column_config.NumberColumn("carbs", step=0.5, format="%.1f"),
            "fat": st.column_config.NumberColumn("fat", step=0.5, format="%.1f"),
        },
        key="meals_editor",
    )

    b1, b2 = st.columns(2)

    with b1:
        if st.button("Save changes", type="primary", use_container_width=True):
            changed_pos = []
            for i in range(len(df_view)):
                old_row = df_view.iloc[i]
                new_row = edited.iloc[i]
                if (
                    str(old_row["name"]) != str(new_row["name"])
                    or str(old_row["day_type"]) != str(new_row["day_type"])
                    or abs(float(old_row["kcal"]) - float(new_row["kcal"])) > 1e-9
                    or abs(float(old_row["protein"]) - float(new_row["protein"])) > 1e-9
                    or abs(float(old_row["carbs"]) - float(new_row["carbs"])) > 1e-9
                    or abs(float(old_row["fat"]) - float(new_row["fat"])) > 1e-9
                ):
                    changed_pos.append(i)

            if not changed_pos:
                st.info("No changes.")
            else:
                errors = 0
                for pos in changed_pos:
                    meal_id = id_list[pos]
                    r = edited.iloc[pos]
                    payload = {
                        "name": _norm_name(str(r["name"])),
                        "day_type": str(r["day_type"]).strip().lower(),
                        "target_kcal": float(r["kcal"]),
                        "target_protein": float(r["protein"]),
                        "target_carbs": float(r["carbs"]),
                        "target_fat": float(r["fat"]),
                    }
                    rr = api_put(f"/meals/{meal_id}", payload=payload, timeout=30)
                    if rr.status_code >= 400:
                        errors += 1
                        st.error(rr.text)

                if errors == 0:
                    st.success(f"Saved ({len(changed_pos)} meal(s)).")
                    st.rerun()

    with b2:
        selected_pos = _selected_pos_indices(edited)
        selected_ids = [id_list[p] for p in selected_pos] if selected_pos else []

        if st.button("Delete selected", type="secondary", use_container_width=True, disabled=(len(selected_ids) == 0)):
            errors = 0
            for meal_id in selected_ids:
                rr = api_delete(f"/meals/{int(meal_id)}", timeout=30)
                if rr.status_code >= 400:
                    errors += 1
                    st.error(rr.text)

            if errors == 0:
                st.success(f"Deleted ({len(selected_ids)} meal(s)).")
                st.rerun()


# -------------------------
# OPTIMIZE (with remove selected)
# -------------------------
def render_optimize():
    st.header("Optimize")

    try:
        meals = get_meals()
        ings = get_ingredients()
    except Exception as e:
        st.error(f"Backend not reachable: {e}")
        return

    if not meals:
        st.info("Create at least one meal first.")
        return
    if not ings:
        st.info("Create at least one ingredient first.")
        return

    label_to_id = _labels_no_id(meals)
    chosen_label = st.selectbox("Meal", list(label_to_id.keys()))
    meal_id = int(label_to_id[chosen_label])

    meal = get_meal(meal_id)
    targets = _extract_targets(meal)

    st.markdown(
        f"<div class='card'>"
        f"<div class='card-title'>Targets</div>"
        f"<span class='chip'>{_fmt(targets['kcal'],0)} kcal</span>"
        f"<span class='chip'>{_fmt(targets['protein'])} P</span>"
        f"<span class='chip'>{_fmt(targets['carbs'])} C</span>"
        f"<span class='chip'>{_fmt(targets['fat'])} F</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

    id_to_name = {int(i["id"]): str(i["name"]) for i in ings}
    name_to_id = {str(i["name"]): int(i["id"]) for i in ings}
    ingredient_names = sorted(name_to_id.keys(), key=lambda x: x.lower())

    if "opt_items" not in st.session_state:
        st.session_state["opt_items"] = []
    if "opt_last_result" not in st.session_state:
        st.session_state["opt_last_result"] = None
    if "opt_last_payload" not in st.session_state:
        st.session_state["opt_last_payload"] = None
    if "opt_last_meal_id" not in st.session_state:
        st.session_state["opt_last_meal_id"] = None

    if st.session_state["opt_last_meal_id"] != meal_id:
        st.session_state["opt_last_meal_id"] = meal_id
        st.session_state["opt_items"] = []
        st.session_state["opt_last_result"] = None
        st.session_state["opt_last_payload"] = None

    preset_shake = [
        (SHAKE_LATTE_ID, 250.0, 10000.0),
        (SHAKE_WHEY_CHOC_ID, 25.0, 10000.0),
        (SHAKE_WHEY_NATURAL_ID, 0.0, 10000.0),
        (SHAKE_AVENA_ID, 0.0, 10000.0),
        (SHAKE_C_RICE_ID, 0.0, 10000.0),
        (SHAKE_MANDORLE_ID, 0.0, 10000.0),
    ]

    st.markdown("<div class='spacer-5'></div>", unsafe_allow_html=True)

    pc1, pc2 = st.columns([1, 3])
    with pc1:
        if st.button("Shake", type="secondary", use_container_width=True):
            merged = {int(r["ingredient_id"]): r for r in st.session_state["opt_items"]}
            missing = []
            for ing_id, mn, mx in preset_shake:
                if int(ing_id) not in id_to_name:
                    missing.append(int(ing_id))
                    continue
                merged[int(ing_id)] = {"ingredient_id": int(ing_id), "min_g": float(mn), "max_g": float(mx)}
            st.session_state["opt_items"] = list(merged.values())
            st.session_state["opt_last_result"] = None
            st.session_state["opt_last_payload"] = None
            if missing:
                st.warning(f"Missing ingredient IDs in DB: {missing}")
            st.rerun()

    st.subheader("Ingredients (constraints)")

    a1, a2, a3 = st.columns([2, 1, 1])
    with a1:
        sel_name = st.selectbox("Ingredient", ingredient_names, key="opt_sel_ing_name")
        sel_id = int(name_to_id[sel_name])
    with a2:
        mn = st.number_input("min_g", min_value=0.0, value=0.0, step=1.0, format="%.0f", key="opt_min")
    with a3:
        mx = st.number_input("max_g", min_value=0.0, value=10000.0, step=10.0, format="%.0f", key="opt_max")

    addc, clearc = st.columns(2)
    with addc:
        if st.button("Add / update", type="primary", use_container_width=True):
            merged = {int(r["ingredient_id"]): r for r in st.session_state["opt_items"]}
            merged[sel_id] = {"ingredient_id": sel_id, "min_g": float(mn), "max_g": float(mx)}
            st.session_state["opt_items"] = sorted(
                list(merged.values()),
                key=lambda r: id_to_name.get(int(r["ingredient_id"]), ""),
            )
            st.session_state["opt_last_result"] = None
            st.session_state["opt_last_payload"] = None
            st.rerun()

    with clearc:
        if st.button("Clear list", type="secondary", use_container_width=True):
            st.session_state["opt_items"] = []
            st.session_state["opt_last_result"] = None
            st.session_state["opt_last_payload"] = None
            st.rerun()

    items = st.session_state["opt_items"]
    if items:
        view_rows = []
        for r in items:
            iid = int(r["ingredient_id"])
            view_rows.append(
                {
                    "Select": False,
                    "ingredient_id": iid,
                    "ingredient": id_to_name.get(iid, f"(missing id {iid})"),
                    "min_g": float(r.get("min_g", 0.0)),
                    "max_g": float(r.get("max_g", 10000.0)),
                }
            )
        df_view = pd.DataFrame(view_rows).sort_values("ingredient", kind="stable").reset_index(drop=True)

        edited_constraints = st.data_editor(
            df_view.drop(columns=["ingredient_id"]),
            use_container_width=True,
            hide_index=True,
            num_rows="fixed",
            column_config={
                "Select": st.column_config.CheckboxColumn(""),
                "ingredient": st.column_config.TextColumn("ingredient", disabled=True),
                "min_g": st.column_config.NumberColumn("min_g", step=1.0, format="%.0f"),
                "max_g": st.column_config.NumberColumn("max_g", step=10.0, format="%.0f"),
            },
            key="opt_constraints_editor",
        )

        new_items = []
        for idx in range(len(df_view)):
            iid = int(df_view.iloc[idx]["ingredient_id"])
            new_items.append(
                {
                    "ingredient_id": iid,
                    "min_g": float(edited_constraints.iloc[idx].get("min_g", 0.0)),
                    "max_g": float(edited_constraints.iloc[idx].get("max_g", 10000.0)),
                }
            )
        new_items = sorted(new_items, key=lambda r: id_to_name.get(int(r["ingredient_id"]), ""))
        if new_items != st.session_state["opt_items"]:
            st.session_state["opt_items"] = new_items
            st.session_state["opt_last_result"] = None
            st.session_state["opt_last_payload"] = None

        selected_pos = _selected_pos_indices(edited_constraints)
        remove_ids = [int(df_view.iloc[p]["ingredient_id"]) for p in selected_pos] if selected_pos else []

        if st.button("Remove selected", type="secondary", use_container_width=True, disabled=(len(remove_ids) == 0)):
            st.session_state["opt_items"] = [r for r in st.session_state["opt_items"] if int(r["ingredient_id"]) not in set(remove_ids)]
            st.session_state["opt_last_result"] = None
            st.session_state["opt_last_payload"] = None
            st.rerun()
    else:
        st.caption("Add at least 1 ingredient to optimize.")

    disabled = len(st.session_state["opt_items"]) == 0
    if st.button("Optimize", type="primary", use_container_width=True, disabled=disabled):
        payload = {
            "gram_step": float(GRAM_STEP),
            "items": [
                {"ingredient_id": int(r["ingredient_id"]), "min_g": float(r["min_g"]), "max_g": float(r["max_g"])}
                for r in st.session_state["opt_items"]
            ],
        }
        r = api_post(f"/meals/{meal_id}/optimize", payload=payload, timeout=60)
        if r.status_code >= 400:
            st.error(r.text)
            return

        st.session_state["opt_last_result"] = r.json()
        st.session_state["opt_last_payload"] = payload
        st.rerun()

    data = st.session_state.get("opt_last_result")
    if data:
        total_kcal = float(data.get("total_kcal", 0.0))
        total_protein = float(data.get("total_protein", 0.0))
        total_carbs = float(data.get("total_carbs", 0.0))
        total_fat = float(data.get("total_fat", 0.0))

        st.subheader("Summary")
        c1, c2 = st.columns(2, gap="small")
        c3, c4 = st.columns(2, gap="small")

        with c1:
            st.markdown(
                f"<div class='cardwrap'>{_macro_card_html_compact('Kcal', total_kcal, targets['kcal'], 'kcal', 'kcal')}</div>",
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f"<div class='cardwrap'>{_macro_card_html_compact('Protein', total_protein, targets['protein'], 'g', 'protein')}</div>",
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f"<div class='cardwrap'>{_macro_card_html_compact('Carbs', total_carbs, targets['carbs'], 'g', 'carbs')}</div>",
                unsafe_allow_html=True,
            )
        with c4:
            st.markdown(
                f"<div class='cardwrap'>{_macro_card_html_compact('Fat', total_fat, targets['fat'], 'g', 'fat')}</div>",
                unsafe_allow_html=True,
            )

        st.divider()

        eps = 1e-9
        grams_rows = data.get("grams", []) or []
        used = [{"ingredient": r["ingredient_name"], "grams": float(r["grams"])} for r in grams_rows if abs(float(r["grams"])) > eps]
        unused = [{"ingredient": r["ingredient_name"], "grams": float(r["grams"])} for r in grams_rows if abs(float(r["grams"])) <= eps]

        st.subheader("Result")
        if used:
            st.dataframe(pd.DataFrame(used).sort_values("ingredient", kind="stable"), use_container_width=True, hide_index=True)
        else:
            st.info("No ingredients selected by the optimizer.")

        if unused:
            with st.expander("Excluded ingredients", expanded=False):
                st.dataframe(pd.DataFrame(unused).sort_values("ingredient", kind="stable"), use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Save")

        default_name = f"{meal.get('name','Meal')} (optimized)"
        save_name = st.text_input("Name", value=default_name, key="save_opt_name")

        if st.button("Save optimized meal", type="primary", use_container_width=True):
            last_payload = st.session_state.get("opt_last_payload")
            if not last_payload:
                st.error("No optimization payload found.")
                return

            save_payload = {
                "meal_id": int(meal_id),
                "name": _norm_name(save_name),
                "gram_step": float(GRAM_STEP),
                "items": last_payload["items"],
            }
            rr = api_post("/optimized-meals", payload=save_payload, timeout=60)
            if rr.status_code >= 400:
                st.error(rr.text)
            else:
                st.success("Saved.")
                st.rerun()


# -------------------------
# SAVED (ingredient + grams only) + rename/update saved meal name
# -------------------------
def render_saved():
    st.header("Saved optimized meals")

    try:
        saved = get_optimized_meals()
    except Exception as e:
        st.error(f"Backend not reachable: {e}")
        return

    if not saved:
        st.info("Nothing saved yet.")
        return

    label_to_id = _labels_no_id(saved)
    chosen_label = st.selectbox("Select", list(label_to_id.keys()))
    opt_id = int(label_to_id[chosen_label])

    data = get_optimized_meal(opt_id)

    base_meal_id = data.get("meal_id") or data.get("base_meal_id")
    base_meal_name = str(data.get("base_meal_name", "")).strip()
    day_type = str(data.get("day_type", "")).strip().lower()

    # ---- Rename / update name ----
    st.subheader("Name")
    current_name = str(data.get("name", "")).strip()
    new_name = st.text_input("Update saved meal name", value=current_name, key=f"saved_name_{opt_id}")

    c1, c2 = st.columns([1, 2])
    with c1:
        if st.button("Update name", type="primary", use_container_width=True):
            payload = {"name": _norm_name(new_name)}
            rr = api_put(f"/optimized-meals/{opt_id}", payload=payload, timeout=40)
            if rr.status_code >= 400:
                st.error(rr.text)
            else:
                st.success("Name updated.")
                st.rerun()
    with c2:
        st.caption("")

    base_targets = None
    if base_meal_id is not None:
        try:
            base_meal = get_meal(int(base_meal_id))
            base_targets = _extract_targets(base_meal)
        except Exception:
            base_targets = None

    st.markdown(
        f"<div class='card'>"
        f"<div class='card-title'>{data.get('name','')}</div>"
        f"<span class='muted'>Base meal:</span> {base_meal_name or '-'} &nbsp;·&nbsp; "
        f"<span class='muted'>Day:</span> {day_type or '-'}"
        f"</div>",
        unsafe_allow_html=True,
    )

    total_kcal = float(data.get("total_kcal", 0.0))
    total_protein = float(data.get("total_protein", 0.0))
    total_carbs = float(data.get("total_carbs", 0.0))
    total_fat = float(data.get("total_fat", 0.0))

    tgt = base_targets or {"kcal": total_kcal, "protein": total_protein, "carbs": total_carbs, "fat": total_fat}

    st.subheader("Summary")
    c1, c2 = st.columns(2, gap="small")
    c3, c4 = st.columns(2, gap="small")

    with c1:
        st.markdown(
            f"<div class='cardwrap'>{_macro_card_html_compact('Kcal', total_kcal, tgt['kcal'], 'kcal', 'kcal')}</div>",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"<div class='cardwrap'>{_macro_card_html_compact('Protein', total_protein, tgt['protein'], 'g', 'protein')}</div>",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f"<div class='cardwrap'>{_macro_card_html_compact('Carbs', total_carbs, tgt['carbs'], 'g', 'carbs')}</div>",
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            f"<div class='cardwrap'>{_macro_card_html_compact('Fat', total_fat, tgt['fat'], 'g', 'fat')}</div>",
            unsafe_allow_html=True,
        )

    st.divider()

    items = data.get("items", []) or []
    eps = 1e-9

    used_rows = []
    excluded_rows = []
    for it in items:
        g = float(it.get("grams", 0.0))
        row = {"ingredient": it.get("ingredient_name", ""), "grams": g}
        if abs(g) <= eps:
            excluded_rows.append(row)
        else:
            used_rows.append(row)

    st.subheader("Ingredients")
    if used_rows:
        st.dataframe(pd.DataFrame(used_rows).sort_values("ingredient", kind="stable"), use_container_width=True, hide_index=True)
    else:
        st.info("No ingredients selected (all grams are 0).")

    if excluded_rows:
        with st.expander("Excluded ingredients", expanded=False):
            st.dataframe(pd.DataFrame(excluded_rows).sort_values("ingredient", kind="stable"), use_container_width=True, hide_index=True)

    st.divider()
    if st.button("Delete", type="secondary", use_container_width=True):
        rr = api_delete(f"/optimized-meals/{opt_id}", timeout=40)
        if rr.status_code >= 400:
            st.error(rr.text)
        else:
            st.success("Deleted.")
            st.rerun()


# -------------------------
# Router
# -------------------------
if st.session_state["route"] == "Home":
    render_home()
elif st.session_state["route"] == "Ingredients":
    render_ingredients()
elif st.session_state["route"] == "Meals":
    render_meals()
elif st.session_state["route"] == "Optimize":
    render_optimize()
else:
    render_saved()