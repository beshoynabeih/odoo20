# -*- coding: utf-8 -*-
import json
import logging
from collections import OrderedDict
import re, time, datetime
from odoo import http
from odoo.http import request
from odoo.addons.niyu_ai_analytics.services.ai_service import NiyuAIService

_logger = logging.getLogger(__name__)


# -----------------------
# Helpers (formatting)
# -----------------------

PREFERRED_LABEL_KEYS = (
    "date", "month", "day", "label", "name",
    "country", "country_name", "category", "product", "partner"
)
_month_map = {
    'jan':1,'january':1,'feb':2,'february':2,'mar':3,'march':3,'apr':4,'april':4,
    'may':5,'jun':6,'june':6,'jul':7,'july':7,'aug':8,'august':8,'sep':9,'sept':9,'september':9,
    'oct':10,'october':10,'nov':11,'november':11,'dec':12,'december':12
}

# --- KPI number humanizer ---
_SUFFIXES = [(1e12, 'T'), (1e9, 'B'), (1e6, 'M'), (1e3, 'K')]

def _humanize_number(value, currency=None, precision=2):
    """Return compact human-readable string, e.g., 29177944.16 -> '29.18M' or '₹29.18M'."""
    try:
        n = float(value)
    except Exception:
        return str(value)

    sign = "-" if n < 0 else ""
    n_abs = abs(n)
    suffix = ""
    for th, suf in _SUFFIXES:
        if n_abs >= th:
            n_abs /= th
            suffix = suf
            break

    s = f"{n_abs:.{precision}f}"
    if "." in s:  # trim trailing zeros
        s = s.rstrip("0").rstrip(".")

    cur = (currency or "").strip()
    if cur:
        # Place sign before symbol for clarity: -₹29.18M
        return f"{sign}{cur}{s}{suffix}"
    return f"{sign}{s}{suffix}"

def _extract_currency_symbol(row):
    """Best-effort currency symbol finder from a SQL row."""
    for k, v in row.items():
        kl = str(k).lower()
        if kl in ("currency", "currency_symbol", "symbol"):
            vs = str(v or "").strip()
            if vs:
                return vs
    return None


# What users/LLM might say vs what you support
TYPE_SYNONYMS = {
    'area': 'line',
    'spline': 'line',
    'smooth line': 'line',
    'column': 'bar',
    'columns': 'bar',
    'stacked': 'multi-bar',
    'stacked bar': 'multi-bar',
    'grouped bar': 'multi-bar',
    'clustered bar': 'multi-bar',
    'donut': 'pie',
    'doughnut': 'pie',
    'multi bar': 'multi-bar',
    'multi line': 'multi-line',
}



def _get_supported_chart_types():
    field = request.env['niyu.widget']._fields.get('widget_type')
    if not field or not getattr(field, 'selection', None):
        return []
    return [key for key, _label in field.selection]

def _looks_date_like(x):
    if isinstance(x, (int, float)):  # years like 2024 are fine
        return 1900 <= int(x) <= 2100
    s = str(x or "").strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y/%m/%d"):
        try:
            datetime.datetime.strptime(s, fmt); return True
        except Exception:
            pass
    # month names (Jan, January 2025, etc.)
    m = re.match(r"^\s*([A-Za-z]+)(?:\s+\d{4})?\s*$", s)
    return bool(m and m.group(1).lower() in _month_map)

def _infer_chart_type_from_xy(xy, supported):
    labels = (xy.get("labels") or {}).get("data") or []
    label_name = str((xy.get("labels") or {}).get("label") or "").lower()
    datasets = xy.get("datasets") or []
    series_count = len(datasets)

    looks_time = any(k in label_name for k in ("date","day","month","year")) or all(
        _looks_date_like(lbl) for lbl in labels[:min(5, len(labels))]
    )

    if looks_time:
        if series_count > 1 and 'multi-line' in supported: return 'multi-line'
        if 'line' in supported: return 'line'

    if series_count <= 1 and len(labels) <= 8 and 'pie' in supported:
        return 'pie'

    if series_count > 1 and 'multi-bar' in supported:
        return 'multi-bar'

    if 'bar' in supported: return 'bar'
    if supported: return supported[0]
    return None

# --- Language-map flattening helpers (Odoo 18 sometimes returns name fields as {"en_US": "..."}) ---

_LANG_KEY_RE = re.compile(r'^[a-z]{2}(?:_[A-Z]{2})?$')

def _user_lang():
    try:
        lang = (request.env.user.lang or 'en_US')
    except Exception:
        lang = 'en_US'
    return lang.replace('-', '_')

def _is_lang_map(val):
    return isinstance(val, dict) and val and all(_LANG_KEY_RE.match(str(k)) for k in val.keys())

def _pick_lang_from_map(d, prefer=None):
    """Choose the best string from a language map."""
    if not _is_lang_map(d):
        return d
    prefer = (prefer or _user_lang())
    # exact match
    if d.get(prefer):
        return d[prefer]
    # base like 'en'
    base = prefer.split('_')[0]
    if d.get(base):
        return d[base]
    # common fallbacks
    for k in ('en_US', 'en'):
        if d.get(k):
            return d[k]
    # first non-empty, else first
    for v in d.values():
        if v:
            return v
    return ''

def _stringify_label(val):
    """Force any label to a plain string (flatten lang-maps, lists, bytes, or JSON-ify dicts)."""
    v = _pick_lang_from_map(val, _user_lang())
    if isinstance(v, (list, tuple, set)):
        return ", ".join(str(x) for x in v)
    if isinstance(v, bytes):
        try:
            return v.decode('utf-8', errors='replace')
        except Exception:
            return str(v)
    if isinstance(v, dict):
        # Non language-map dict: keep charts safe by stringifying
        try:
            return json.dumps(v, ensure_ascii=False)
        except Exception:
            return str(v)
    return v


def _normalize_widget_type(req_type, wclass, dataset_count, supported):
    if wclass != 'chart':
        return None
    t = (req_type or '').lower().strip()
    t = TYPE_SYNONYMS.get(t, t)
    if t not in supported:
        # soft default
        t = 'line' if 'line' in supported else ('bar' if 'bar' in supported else (supported[0] if supported else None))
    # prefer multi-* when multiple datasets
    if dataset_count > 1:
        if t == 'line' and 'multi-line' in supported:
            t = 'multi-line'
        elif t == 'bar' and 'multi-bar' in supported:
            t = 'multi-bar'
    return t


def _label_sort_key(lbl):
    # numeric
    if isinstance(lbl, (int, float)):
        return (0, 0, float(lbl))
    s = str(lbl or "").strip()
    # ISO dates
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y/%m/%d"):
        try:
            dt = datetime.datetime.strptime(s, fmt)
            return (0, 1, dt)
        except Exception:
            pass
    # Month or "Mon YYYY"
    m = re.match(r"^\s*([A-Za-z]+)\s*(\d{4})?\s*$", s)
    if m:
        name = m.group(1).lower()
        if name in _month_map:
            year = int(m.group(2)) if m.group(2) else 9999
            return (0, 2, (year, _month_map[name]))
    # fallback: stable alpha order
    return (1, 0, s.lower())

# -----------------------
# LLM Hints for SQL
# -----------------------
ODOO_HINTS = {
    "display_name_rules": [
        "Prefer human-friendly fields like name, display_name, product_name, partner_name, default_code, email.",
        "If only IDs exist, JOIN to fetch the name field from the related table (e.g., product_template.name for products, res_partner.name for partners).",
        "Alias readable columns clearly, e.g., product_template.name AS product_name, res_partner.name AS customer."
    ],
    "common_joins": [
        "product_product.product_tmpl_id = product_template.id",
        "sale_order_line.product_id = product_product.id",
        "sale_order_line.order_id = sale_order.id",
        "sale_order.partner_id = res_partner.id"
    ],
    "currency_joins": [
        "Sales: sale_order.currency_id = res_currency.id  (use res_currency.symbol AS currency)",
        "Invoices: account_move.currency_id = res_currency.id  (symbol as currency)",
        "Purchases: purchase_order.currency_id = res_currency.id  (symbol as currency)",
        "Lines inherit currency from their parent (SO/PO/Move)."
    ],
    "group_by_rule": (
        "If the SELECT contains aggregates (SUM/AVG/MIN/MAX/COUNT), then every other "
        "selected expression must appear in GROUP BY (use the expression, not the alias). "
        "Typical example with currency:\n"
        "SELECT SUM(so.amount_total) AS total_revenue, rc.symbol AS currency\n"
        "FROM sale_order so JOIN res_currency rc ON so.currency_id = rc.id\n"
        "WHERE so.state IN ('sale','done')\n"
        "  AND EXTRACT(YEAR FROM so.date_order) = EXTRACT(YEAR FROM CURRENT_DATE)\n"
        "GROUP BY rc.symbol"
    ),
    "date_rules": [
        "“this year” => EXTRACT(YEAR FROM <date_col>) = EXTRACT(YEAR FROM CURRENT_DATE)",
        "“this month” => date_trunc('month', <date_col>) = date_trunc('month', CURRENT_DATE)",
        "Avoid hard-coding calendar years unless the user asked for a specific year.",
        "When returning period rows (months/weeks/days), use ORDER BY period ASC so the last row is the current period."
    ],
    "valid_sale_states": ["sale", "done"],
    "semantics": [
        "“top selling products” => rank products by SUM(sale_order_line.product_uom_qty) (quantity sold).",
        "If timeframe is unspecified for sales questions, default to the last 6 months.",
        "For “revenue” wording, use SUM(sale_order_line.price_total).",
        "Always return readable product and/or customer names, never only IDs.",
        "For “revenue/amount/price”, aggregate monetary fields (e.g., SUM(sale_order_line.price_total)) AND include the currency via JOIN to res_currency; alias the symbol as currency.",
        "If result can have multiple currencies, include the currency column and group by it."
    ],
    "limit_rule": "If the result could be large and the user didn’t ask for totals/aggregates, include LIMIT 200."
}


NUMERIC_TYPES = (int, float)


def _is_number(v):
    try:
        # Accept ints/floats or numeric-ish strings
        if isinstance(v, (int, float)):
            return True
        if v is None:
            return False
        s = str(v).strip().replace(",", "")
        float(s)
        return True
    except Exception:
        return False


def _pretty_header(s):
    return str(s or "").replace("_", " ").title()


def _detect_label_key(rows):
    """Pick a reasonable x-axis / category column."""
    if not rows:
        return None
    sample = rows[0]
    keys = list(sample.keys())

    # 1) Prefer well-known label keys
    for key in keys:
        if key.lower() in PREFERRED_LABEL_KEYS:
            return key

    # 2) Otherwise first non-numeric column
    for key in keys:
        if not _is_number(sample[key]):
            return key

    # 3) Fallback to first key
    return keys[0]

def _ensure_unique(name, used):
    base = name or "Series"
    candidate = base
    i = 2
    while candidate in used:
        candidate = f"{base} ({i})"
        i += 1
    used.add(candidate)
    return candidate

def _format_kpi_plus(rows):
    """
    Standard KPI payload (always returns a comparison object) + readable_value:
    - Time-based KPIs -> basis="previous_period"
    - Non-comparable KPIs -> basis="none"
    """
    def first_numeric(d):
        for k, v in d.items():
            if _is_number(v):
                return float(v)
        return 0.0

    def round2(x):
        return None if x is None else float(f"{x:.2f}")

    if not rows:
        return {
            "value": 0.0,
            "readable_value": _humanize_number(0.0),
            "comparison": {"basis": "none", "value": None, "delta": None, "delta_pct": None},
        }

    # A) single-row (prefer explicit 'value' and 'previous')
    if len(rows) == 1:
        r = rows[0]
        name_map = {k.lower(): k for k in r.keys()}

        cur = float(r[name_map['value']]) if 'value' in name_map and _is_number(r[name_map['value']]) else first_numeric(r)
        cur_sym = _extract_currency_symbol(r)

        prev = None
        for pk in ('previous', 'prev', 'last_month', 'last_year', 'prior', 'compare'):
            if pk in name_map and _is_number(r[name_map[pk]]):
                prev = float(r[name_map[pk]])
                break

        if prev is None:
            return {
                "value": round2(cur),
                "readable_value": _humanize_number(cur, cur_sym),
                "comparison": {"basis": "none", "value": None, "delta": None, "delta_pct": None},
            }

        delta = cur - prev
        delta_pct = (delta / prev * 100.0) if prev else None
        return {
            "value": round2(cur),
            "readable_value": _humanize_number(cur, cur_sym),
            "comparison": {
                "basis": "previous_period",
                "value": round2(prev),
                "delta": round2(delta),
                "delta_pct": round2(delta_pct),
            },
        }

    # B) two+ rows with a label column (last = current, previous = prior)
    label_key = _detect_label_key(rows)
    if label_key:
        num_key = next((k for k in rows[0].keys() if k != label_key and _is_number(rows[0][k])), None)
        if num_key and len(rows) >= 2:
            cur_row = rows[-1]
            prev_row = rows[-2]
            cur = float(cur_row.get(num_key) or 0.0)
            prev = float(prev_row.get(num_key) or 0.0)
            cur_sym = _extract_currency_symbol(cur_row) or _extract_currency_symbol(prev_row)

            delta = cur - prev
            delta_pct = (delta / prev * 100.0) if prev else None
            return {
                "value": round2(cur),
                "readable_value": _humanize_number(cur, cur_sym),
                "comparison": {
                    "basis": "previous_period",
                    "value": round2(prev),
                    "delta": round2(delta),
                    "delta_pct": round2(delta_pct),
                },
            }
        # Only one data row → non-comparable
        cur = round2(first_numeric(rows[-1]))
        return {
            "value": cur,
            "readable_value": _humanize_number(cur),
            "comparison": {"basis": "none", "value": None, "delta": None, "delta_pct": None},
        }

    # C) fallback → non-comparable single number
    cur = round2(first_numeric(rows[0]))
    return {
        "value": cur,
        "readable_value": _humanize_number(cur),
        "comparison": {"basis": "none", "value": None, "delta": None, "delta_pct": None},
    }





SQL_SELECT_ONLY = re.compile(r"^\s*SELECT\b", re.IGNORECASE | re.DOTALL)

def _sanitize_and_prepare_sql(sql, company_id, hard_limit=5000):
    if not sql or not SQL_SELECT_ONLY.match(sql):
        raise ValueError("Only SELECT statements are allowed.")
    up = f" {sql.upper()} "
    forbidden = [";--", "/*", "*/", " DROP ", " DELETE ", " UPDATE ", " INSERT ",
                 " ALTER ", " CREATE ", " GRANT ", " REVOKE ", " COPY ", " DO ", " EXECUTE "]
    if any(tok in up for tok in forbidden):
        raise ValueError("Disallowed SQL token detected.")
    # Support both legacy placeholder and a simpler token
    out = sql.replace("(SELECT id FROM res_company LIMIT 1)", str(company_id))
    out = out.replace("__COMPANY_ID__", str(company_id))
    # Enforce a hard LIMIT if none present
    if " LIMIT " not in up:
        out = f"{out.rstrip()}\nLIMIT {hard_limit}"
    return out

# NEW: single-cursor version of _run_query_raw
def _run_query_raw_cr(cr, sql, company_id, hard_limit=5000):
    final_sql = _sanitize_and_prepare_sql(sql, company_id, hard_limit=hard_limit)
    t0 = time.time()
    cr.execute(final_sql)
    rows = cr.dictfetchall()
    if rows:
        ulang = _user_lang()
        for r in rows:
            for k, v in list(r.items()):
                if _is_lang_map(v):
                    r[k] = _pick_lang_from_map(v, ulang)
    dt_ms = (time.time() - t0) * 1000.0
    if len(rows) > 20000:
        _logger.warning("Huge result (%s rows) for dashboard query; consider LIMIT.", len(rows))
    _logger.info("Dashboard SQL (single-cr): %d rows in %.1f ms | %s", len(rows), dt_ms, (sql or "")[:500])
    return rows


def _run_query_raw(sql, company_id):
    final_sql = _sanitize_and_prepare_sql(sql, company_id)
    with request.env.registry.cursor() as cr:
        # Set sane limits per query
        cr.execute("SET LOCAL statement_timeout = %s", (15000,))  # 15s
        # Use user's TZ for date_trunc/extract if available
        tz = (getattr(request.env.user, 'tz', None) or 'UTC')
        cr.execute("SET LOCAL TIME ZONE %s", (tz,))
        t0 = time.time()
        cr.execute(final_sql)
        rows = cr.dictfetchall()
        if rows:
            ulang = _user_lang()
            for r in rows:
                for k, v in list(r.items()):
                    if _is_lang_map(v):
                        r[k] = _pick_lang_from_map(v, ulang)
        dt_ms = (time.time() - t0) * 1000.0
        if len(rows) > 20000:
            _logger.warning("Huge result (%s rows) for dashboard query; consider LIMIT.", len(rows))
        _logger.info("Dashboard SQL: %d rows in %.1f ms | %s", len(rows), dt_ms, final_sql[:500])
        return rows



def _format_kpi(rows):
    """KPI expects single row, single col -> {'value': X}"""
    if not rows:
        return {"value": 0}
    r0 = rows[0]
    if len(r0) == 1:
        return {"value": list(r0.values())[0]}
    # If more than 1 column, try to find a numeric
    for k, v in r0.items():
        if _is_number(v):
            return {"value": v}
    return {"value": 0}


def _format_table(rows):
    if not rows:
        return {"columns": [], "rows": []}
    cols = [{"field": k, "headerName": _pretty_header(k)} for k in rows[0].keys()]
    norm_rows = []
    for i, row in enumerate(rows):
        r = dict(row)
        if "id" not in r:
            r["id"] = i
        norm_rows.append(r)
    return {"columns": cols, "rows": norm_rows}


def _format_bubble_from_rows(rows):
    """
    Expect columns roughly like: x, y, r (or radius/size), and optional name/label.
    """
    if not rows:
        return {"datasets": [{"label": "Bubble", "data": []}]}

    # Find mapping
    keys = list(rows[0].keys())
    key_map = {"x": None, "y": None, "r": None, "name": None}

    lowered = [k.lower() for k in keys]
    # direct matches
    for i, k in enumerate(lowered):
        if k == "x" and key_map["x"] is None:
            key_map["x"] = keys[i]
        if k == "y" and key_map["y"] is None:
            key_map["y"] = keys[i]
        if k in ("r", "radius", "size") and key_map["r"] is None:
            key_map["r"] = keys[i]
        if k in ("name", "label") and key_map["name"] is None:
            key_map["name"] = keys[i]

    # Fallbacks if not found
    if not key_map["x"] or not key_map["y"] or not key_map["r"]:
        # pick first three numeric columns for x,y,r
        nums = [k for k in keys if _is_number(rows[0][k])]
        if len(nums) >= 3:
            key_map["x"], key_map["y"], key_map["r"] = nums[:3]
        else:
            # nothing usable
            return {"datasets": [{"label": "Bubble", "data": []}]}
    if not key_map["name"]:
        # first non-numeric as name if any
        nonnums = [k for k in keys if not _is_number(rows[0][k])]
        key_map["name"] = nonnums[0] if nonnums else None

    points = []
    for row in rows:
        p = {
            "x": float(row.get(key_map["x"], 0) or 0),
            "y": float(row.get(key_map["y"], 0) or 0),
            "r": float(row.get(key_map["r"], 0) or 0),
        }
        if key_map["name"]:
            p["name"] = row.get(key_map["name"])
        points.append(p)

    return {"datasets": [{"label": "Series", "data": points}]}


def _merge_xy_series(datasets_rows):
    series_store = OrderedDict()
    used_names = set()
    labels_order = []
    label_key_global = None

    for rows, ds_label in datasets_rows:
        if not rows:
            continue
        label_key = _detect_label_key(rows)
        if label_key_global is None:
            label_key_global = label_key

        keys = list(rows[0].keys())
        value_keys = [k for k in keys if k != label_key and _is_number(rows[0][k])]
        if not value_keys:
            continue

        for row in rows:
            raw_lbl = row.get(label_key)
            lbl = _stringify_label(raw_lbl)
            if lbl not in labels_order:
                labels_order.append(lbl)

        base_name = (ds_label or "Series").strip() or "Series"
        multi_cols = len(value_keys) > 1
        for vk in value_keys:
            series_name_base = f"{base_name} - {_pretty_header(vk)}" if multi_cols else base_name
            series_name = _ensure_unique(series_name_base, used_names)
            series_store.setdefault(series_name, {})
            for row in rows:
                raw_lbl = row.get(label_key)
                lbl = _stringify_label(raw_lbl) 
                v = row.get(vk)
                series_store[series_name][lbl] = float(v) if _is_number(v) else 0.0

    # sort once, after collecting all labels
    try:
        labels_order = sorted(labels_order, key=_label_sort_key)
    except Exception:
        pass

    datasets = []
    for s_name, s_map in series_store.items():
        data = [s_map.get(lbl, 0) for lbl in labels_order]
        datasets.append({"label": s_name, "data": data})

    return {
        "labels": {"label": _pretty_header(label_key_global or "Label"), "data": labels_order},
        "datasets": datasets,
    }




# -----------------------
# Controller
# -----------------------

class NiyuAIController(http.Controller):

    # -------- Phase 2 helpers (unchanged small tweaks) --------

    def _get_dashboard_context(self, dashboard):
        if not dashboard or not dashboard.widget_ids:
            return None
        context = []
        for widget in dashboard.widget_ids:
            context.append({
                "name": widget.name,
                "class": widget.widget_class,
                "type": widget.widget_type,
                "datasets": [ds.name for ds in widget.dataset_ids]
            })
        return context

    def _process_and_create_records(self, dashboard, specs, prompt):
        dashboard.sudo().user_prompt_history = f"- {prompt}\n" + (dashboard.user_prompt_history or "")

        WidgetModel = request.env['niyu.widget'].sudo()
        has_prompt = 'prompt' in WidgetModel._fields
        has_summary = 'summary' in WidgetModel._fields

        widget_vals_list = []
        for w in specs.get('widgets', []):
            dataset_vals = [
                (0, 0, {'name': ds.get('name'), 'sql_query': ds.get('sql_query')})
                for ds in (w.get('datasets') or [])
            ]

            vals = {
                'dashboard_id': dashboard.id,
                # IMPORTANT: LLM should provide a clean title here
                'name': w.get('name') or 'Untitled',
                'widget_class': w.get('widget_class'),
                'widget_type': w.get('widget_type'),
                'dataset_ids': dataset_vals,
            }
            if has_prompt:
                vals['prompt'] = w.get('prompt') or prompt
            if has_summary:
                vals['summary'] = w.get('summary') or ''
            supported_types = _get_supported_chart_types()
            dataset_count = len(dataset_vals)
            vals['widget_type'] = _normalize_widget_type(
                w.get('widget_type'),
                w.get('widget_class'),
                dataset_count,
                supported_types,
            )
            widget_vals_list.append(vals)

        if widget_vals_list:
            return WidgetModel.create(widget_vals_list)
        return WidgetModel


    def _serialize_dashboard_state(self, dashboard):
        widgets_data = []
        for widget in dashboard.widget_ids.sorted('sequence'):
            datasets_data = [{
                'id': ds.id,
                'name': ds.name,
                'sql_query': ds.sql_query,
            } for ds in widget.dataset_ids]
            widgets_data.append({
                'id': widget.id,
                'name': widget.name,
                'prompt': getattr(widget, 'prompt', None),
                'summary': getattr(widget, 'summary', None),
                'widget_class': widget.widget_class,
                'widget_type': widget.widget_type,
                'datasets': datasets_data,
            })
        return {'id': dashboard.id, 'name': dashboard.name, 'widgets': widgets_data}


    # -------------------- Phase 2 endpoint --------------------

    @http.route('/niyu/ai/process_prompt', type='json', auth='public', methods=['POST', 'OPTIONS'])
    def process_prompt(self, dashboard_id=None, prompt=None):
        if not prompt:
            return {'error': 'Prompt cannot be empty.'}
        try:
            Dashboard = request.env['niyu.dashboard'].sudo()
            if dashboard_id:
                dashboard = Dashboard.browse(dashboard_id)
                if not dashboard.exists():
                    return {'error': f'Dashboard with ID {dashboard_id} not found.'}
            else:
                dashboard = Dashboard.create({'name': f"New AI Dashboard ({prompt[:30]}...)"})
                request.env.cr.commit()

            dashboard_context = self._get_dashboard_context(dashboard)
            ai_service = NiyuAIService(request.env)
            ui_caps = {
                "widget_types": _get_supported_chart_types(),
                "prefer_multi_series": True,   # guidance for comparison-first charts
                "chart_selection_rules": [
                    # 1) Time series → line (multi-line if 2+ datasets)
                    "If x-axis looks like dates/months/years: use 'line' (or 'multi-line' when multiple datasets).",
                    # 2) Category distribution → bar (multi-bar if 2+ datasets)
                    "If x-axis is categorical with many buckets (>8): use 'bar' (or 'multi-bar').",
                    # 3) Small categorical slice (≤8) → pie
                    "If a single series with ≤8 categories and shares add to a whole: use 'pie'.",
                    # 4) Single scalar metric → KPI
                    "If the result is a single value (e.g., total revenue), use a 'kpi' with comparison if possible.",
                    # 5) Big tables or wide outputs → table
                    "If many columns or >200 rows are expected, use 'table'."
                ],
                "data_contracts": {
                    "xy": {"labels": {"label": "string", "data": "array"},
                        "datasets": [{"label": "string", "data": "array<number>"}]},
                    "kpi": {"value": "number",
                "comparison": {"basis": "previous_period", "value": "number", "delta": "number", "delta_pct": "number|null"}},
                    "table": {"columns": "array", "rows": "array"},
                }
            }
            specs = ai_service.generate_specs(prompt, dashboard_context, odoo_hints=ODOO_HINTS,ui_capabilities=ui_caps)
            self._process_and_create_records(dashboard, specs, prompt)
            request.env.cr.commit()

            updated = self._serialize_dashboard_state(Dashboard.browse(dashboard.id))
            return {'success': True, 'dashboard': updated}
        except (ValueError, RuntimeError) as e:
            _logger.error("AI Prompt Processing Error: %s", e)
            request.env.cr.rollback()
            return {'error': str(e)}
        except Exception as e:
            _logger.exception("Unexpected error during AI prompt processing.")
            request.env.cr.rollback()
            return {'error': 'An unexpected server error occurred. Please check the logs.'}

    # ----------------- Studio CRUD endpoints ------------------

    @http.route('/niyu/dashboard/update_widget', type='json', auth='user', methods=['POST'])
    def update_widget(self, widget_id, values):
        widget = request.env['niyu.widget'].sudo().browse(widget_id)
        if not widget.exists():
            return {'error': 'Widget not found.'}
        try:
            widget.write(values)
            return {'success': True}
        except Exception as e:
            _logger.error("Failed to update widget %s: %s", widget_id, e)
            return {'error': str(e)}

    @http.route('/niyu/dashboard/delete_widget', type='json', auth='user', methods=['POST'])
    def delete_widget(self, widget_id):
        widget = request.env['niyu.widget'].sudo().browse(widget_id)
        if not widget.exists():
            return {'error': 'Widget not found.'}
        try:
            widget.unlink()
            return {'success': True}
        except Exception as e:
            _logger.error("Failed to delete widget %s: %s", widget_id, e)
            return {'error': str(e)}

    # --------------- Phase 4 Data API (Final) -----------------

    def _build_widget_payload(self,  cr, widget, company_id):
        """
        Build the final chart payload with:
        - multi-series support for charts (line/bar -> auto 'multi-*' when >1 series)
        - KPI comparisons via _format_kpi_plus
        - prompt/summary included in every widget payload
        """
        # Optional fields (guarded if not present on model)
        prompt_text = getattr(widget, 'prompt', None)
        summary_text = getattr(widget, 'summary', None)

        wclass = widget.widget_class
        wtype_raw = (widget.widget_type or "").lower() if wclass == "chart" else None

        # ─────────────────────────────────────────────
        # TABLE
        # ─────────────────────────────────────────────
        if wclass == "chart" and wtype_raw == "table":
            for ds in widget.dataset_ids:
                rows = _run_query_raw_cr(cr,ds.sql_query, company_id)
                table = _format_table(rows)
                if table["columns"]:
                    return {
                        "id": widget.id,
                        "title": widget.name,
                        "class": widget.widget_class,
                        "type": widget.widget_type,
                        "prompt": prompt_text,
                        "summary": summary_text,
                        "data": table,  # { columns, rows }
                    }
            # Empty table fallback
            return {
                "id": widget.id,
                "title": widget.name,
                "class": widget.widget_class,
                "type": widget.widget_type,
                "prompt": prompt_text,
                "summary": summary_text,
                "data": {"columns": [], "rows": []},
            }

        # ─────────────────────────────────────────────
        # BUBBLE
        # ─────────────────────────────────────────────
        if wclass == "chart" and wtype_raw == "bubble":
            all_points = []
            for ds in widget.dataset_ids:
                rows = _run_query_raw_cr(cr,ds.sql_query, company_id)
                bubbles = _format_bubble_from_rows(rows)
                for dset in bubbles.get("datasets", []):
                    all_points.extend(dset.get("data", []))
            return {
                "id": widget.id,
                "title": widget.name,
                "class": widget.widget_class,
                "type": widget.widget_type,
                "prompt": prompt_text,
                "summary": summary_text,
                "data": {"datasets": [{"label": widget.name, "data": all_points}]},
            }

        # ─────────────────────────────────────────────
        # KPI (+ comparison)
        # ─────────────────────────────────────────────
        if wclass == "kpi":
            for ds in widget.dataset_ids:
                rows = _run_query_raw_cr(cr,ds.sql_query, company_id)
                return {
                    "id": widget.id,
                    "title": widget.name,
                    "class": widget.widget_class,
                    "type": None,
                    "prompt": prompt_text,
                    "summary": summary_text,
                    "data": _format_kpi_plus(rows),
                }
            # No dataset
            return {
                "id": widget.id,
                "title": widget.name,
                "class": widget.widget_class,
                "type": None,
                "prompt": prompt_text,
                "summary": summary_text,
                "data": {"value": 0},
            }

        # ─────────────────────────────────────────────
        # CHARTS (line/bar/multi-line/multi-bar/pie/others → XY merge)
        # ─────────────────────────────────────────────
        datasets_rows = []
        for ds in widget.dataset_ids:
            rows = _run_query_raw_cr(cr,ds.sql_query, company_id)
            datasets_rows.append((rows, ds.name))

        xy = _merge_xy_series(datasets_rows)  # { labels:{label,data}, datasets:[{label,data}, ...] }

        # Auto-upgrade type to multi-* if multiple series are present
        supported = _get_supported_chart_types()
        series_count = len(xy.get("datasets", []) or [])
        effective_type = _normalize_widget_type(widget.widget_type, wclass, series_count, supported)
        if wclass == "chart" and not effective_type:
            effective_type = _infer_chart_type_from_xy(xy, supported)

        return {
            "id": widget.id,
            "title": widget.name,
            "class": widget.widget_class,
            "type": effective_type,
            "prompt": prompt_text,
            "summary": summary_text,
            "data": xy,
        }


    @http.route('/niyu/dashboard/data/<int:dashboard_id>', type='http', auth='public', methods=['GET', 'OPTIONS'], cors='*')
    def get_dashboard_data(self, dashboard_id, **kw):
        Dashboard = request.env['niyu.dashboard'].sudo()
        dashboard = Dashboard.search([('id', '=', dashboard_id), ('state', '=', 'published')])

        if not dashboard:
            return request.make_json_response({'error': 'Dashboard not found or not published.'}, status=404)

        try:
            company_id = request.env.company.id
            cr = request.env.cr 
            # Set once per request
            cr.execute("SET LOCAL statement_timeout = %s", (15000,))
            tz = (getattr(request.env.user, 'tz', None) or 'UTC')
            cr.execute("SET LOCAL TIME ZONE %s", (tz,))
            widgets_payload = []
            for widget in dashboard.widget_ids:
                try:
                    payload = self._build_widget_payload(cr, widget, company_id)
                    widgets_payload.append(payload)
                except Exception as e:
                    _logger.exception("Failed to build payload for widget %s", widget.id)
                    # Still push a readable error entry for this widget
                    widgets_payload.append({
                        "id": widget.id,
                        "title": widget.name,
                        "class": widget.widget_class,
                        "type": widget.widget_type,
                        "data": {"error": f"Data build failed: {e}"},
                    })

            response_data = {
                "dashboard_id": dashboard.id,
                "dashboard_name": dashboard.name,
                "widgets": widgets_payload,
                "layout": dashboard.layout_json or [],
                # "layout": json.loads(dashboard.layout_json or '[]'),
                # layout_json is a JSON field; no need to json.loads

            }
            return request.make_json_response(response_data)
        except Exception as e:
            _logger.exception("Catastrophic failure fetching dashboard data for ID %s", dashboard_id)
            return request.make_json_response({'error': f'A server error occurred: {e}'}, status=500)

    @http.route('/niyu/dashboard/save_layout', type='json', auth='public', methods=['POST', 'OPTIONS'], cors='*')
    def save_layout(self, dashboard_id, layout):
        _logger.info("Save layout payload: %s , %s", dashboard_id, layout)
        
        dashboard = request.env['niyu.dashboard'].sudo().browse(dashboard_id)
        if not dashboard.exists():
            return {'error': 'Dashboard not found.'}
        try:
        # dashboard.write({'layout_json': json.dumps(layout)})
            dashboard.write({'layout_json': layout})
            return {'success': True}
        except Exception as e:
            _logger.error("Failed to save layout for dashboard %s: %s", dashboard_id, e)
            return {'error': str(e)}


    @http.route('/niyu/dashboard/share/<string:token>', type='http', auth='public', methods=['GET','OPTIONS'])
    def share_dashboard(self, token, **kw):
        Dashboard = request.env['niyu.dashboard'].sudo()
        dash = Dashboard.search([
            ('share_token', '=', token),
            ('state', '=', 'published'),
            ('share_enabled', '=', True)
        ], limit=1)
        if not dash:
            return request.make_response("<h3>Link invalid or disabled.</h3>",
                                        headers=[('Content-Type', 'text/html')], status=404)

        db = request.env.cr.dbname

        html = f"""<!doctype html>
    <html>
    <head>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width,initial-scale=1"/>
    <title>{dash.name} — Dashboard</title>
    <link rel="stylesheet" href="/niyu_ai_analytics/static/lib/niyu_dashboard_app/niyu-dashboard-app.css" />
    <style>html,body,#root{{height:100%;margin:0}}body{{background:#f6f7fb}}</style>
    </head>
    <body>
    <div id="root"></div>
    <!-- ✅ must come FIRST -->
    <script src="/niyu_ai_analytics/static/lib/shims/process-shim.js"></script>
    <!-- then your bundle that writes window.NiyuDashboardApp -->
    <script src="/niyu_ai_analytics/static/lib/niyu_dashboard_app/niyu-dashboard-app.js"></script>
    <script>
        const el = document.getElementById('root');
        // Keep base clean; we'll append ?db=… in the fetch (see section B)
        window.NiyuDashboardApp.mount({{
        element: el,
        apiBaseUrl: "",
        dashboardId: {dash.id}
        }});
    </script>
    </body>
    </html>"""
        return request.make_response(html, headers=[('Content-Type', 'text/html')])


    @http.route('/niyu/ai/dashboard_state', type='json', auth='user', methods=['POST'])
    def dashboard_state(self, dashboard_id=None):
        if not dashboard_id:
            return {'error': 'dashboard_id is required.'}
        Dashboard = request.env['niyu.dashboard'].sudo().browse(dashboard_id)
        if not Dashboard.exists():
            return {'error': 'Dashboard not found.'}
        return {'dashboard': self._serialize_dashboard_state(Dashboard)}
    
    # ---------- NEW: Manifest (widgets list + layout, no data) ----------
    @http.route('/niyu/dashboard/manifest/<int:dashboard_id>', type='http', auth='public', methods=['GET', 'OPTIONS'], cors='*')
    def get_dashboard_manifest(self, dashboard_id, **kw):
        Dashboard = request.env['niyu.dashboard'].sudo()
        dashboard = Dashboard.search([('id', '=', dashboard_id), ('state', '=', 'published')], limit=1)
        if not dashboard:
            return request.make_json_response({'error': 'Dashboard not found or not published.'}, status=404)

        widgets_meta = []
        for w in dashboard.widget_ids.sorted('sequence'):
            widgets_meta.append({
                "id": w.id,
                "title": w.name,
                "class": w.widget_class,
                "type": (w.widget_type or None) if w.widget_class == "chart" else None,
                # "prompt": getattr(w, 'prompt', None),
                "summary": getattr(w, 'summary', None),
                # Keep this light: only ids & names; no SQL, no rows
                # "datasets": [{"id": ds.id, "name": ds.name} for ds in w.dataset_ids],
                # To preserve the widget object shape without shipping data
                "data": None,
            })

        payload = {
            "dashboard_id": dashboard.id,
            "dashboard_name": dashboard.name,
            "widgets": widgets_meta,
            "layout": dashboard.layout_json or [],
        }
        return request.make_json_response(payload)


    # ---------- NEW: Single widget data (exact same payload shape as in dashboard "widgets" array) ----------
    @http.route('/niyu/dashboard/widget/<int:widget_id>/data', type='http', auth='public', methods=['GET', 'OPTIONS'], cors='*')
    def get_widget_data(self, widget_id, **kw):
        Widget = request.env['niyu.widget'].sudo()
        widget = Widget.browse(widget_id)
        if not widget.exists():
            return request.make_json_response({'error': 'Widget not found.'}, status=404)

        dashboard = widget.dashboard_id
        if not dashboard or dashboard.state != 'published':
            return request.make_json_response({'error': 'Parent dashboard not found or not published.'}, status=403)

        try:
            company_id = request.env.company.id
            cr = request.env.cr
            # Match the same sane per-request settings you use elsewhere
            cr.execute("SET LOCAL statement_timeout = %s", (15000,))
            tz = (getattr(request.env.user, 'tz', None) or 'UTC')
            cr.execute("SET LOCAL TIME ZONE %s", (tz,))

            payload = self._build_widget_payload(cr, widget, company_id)
            # Return a single widget object; its shape matches items in the "widgets" array
            return request.make_json_response({"widget": payload})
        except Exception as e:
            _logger.exception("Error building widget %s payload", widget_id)
            return request.make_json_response({'error': f'A server error occurred: {e}'}, status=500)
