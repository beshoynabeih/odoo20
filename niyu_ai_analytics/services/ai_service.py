# -*- coding: utf-8 -*-
import json
import logging
import re
from openai import OpenAI
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)

# This map is the secret sauce for focusing the AI. Keep it updated.
CORE_KEYWORD_MAP_SQL = {
    # Common Nouns -> Odoo Models
    'customer': 'res.partner', 'customers': 'res.partner',
    'salesperson': 'res.users',
    'sales person': 'res.users',
    'salesman': 'res.users',
    'sales rep': 'res.users',
    'account manager': 'res.users',
    'contact': 'res.partner', 'contacts': 'res.partner',
    'partner': 'res.partner', 'partners': 'res.partner',
    'supplier': 'res.partner', 'suppliers': 'res.partner',
    'vendor': 'res.partner', 'vendors': 'res.partner',
    'company': 'res.company', 'companies': 'res.company',
    'user': 'res.users', 'users': 'res.users',
    'employee': 'hr.employee', 'employees': 'hr.employee',
    'product': 'product.product', 'products': 'product.product',
    'item': 'product.product', 'items': 'product.product',
    'service': 'product.product', 'services': 'product.product',
    'sale': 'sale.order', 'sales': 'sale.order',
    'order': 'sale.order', 'orders': 'sale.order',
    'quotation': 'sale.order', 'quotations': 'sale.order',
    'so': 'sale.order',
    'line': ['sale.order.line', 'account.move.line', 'purchase.order.line'],
    'lines': ['sale.order.line', 'account.move.line', 'purchase.order.line'],
    'invoice': 'account.move', 'invoices': 'account.move',
    'bill': 'account.move', 'bills': 'account.move',
    'entry': 'account.move.line', 'entries': 'account.move.line',
    'journal': ['account.journal', 'account.move.line'],
    'payment': 'account.payment', 'payments': 'account.payment',
    'bank': ['account.bank.statement', 'res.partner.bank'],
    'statement': 'account.bank.statement.line',
    'purchase': 'purchase.order', 'purchases': 'purchase.order',
    'po': 'purchase.order',
    'lead': 'crm.lead', 'leads': 'crm.lead',
    'opportunity': 'crm.lead', 'opportunities': 'crm.lead',
    'task': 'project.task', 'tasks': 'project.task',
    'project': 'project.project', 'projects': 'project.project',
    'stock': ['stock.quant', 'product.product', 'stock.move'],
    'inventory': ['stock.quant', 'product.product', 'stock.inventory', 'stock.move'],
    'quantity': ['stock.quant', 'product.product', 'sale.order.line', 'purchase.order.line'],
    'move': ['stock.move', 'account.move'], 'moves': ['stock.move', 'account.move'],
    'location': 'stock.location', 'locations': 'stock.location',
    'warehouse': 'stock.warehouse', 'warehouses': 'stock.warehouse',
    'attribute': 'product.attribute', 'attributes': 'product.attribute',
    'value': 'product.attribute.value', 'values': 'product.attribute.value',
    'category': ['product.category', 'res.partner.category'], 'categories': ['product.category', 'res.partner.category'],
    'tag': 'crm.tag', 'tags': 'crm.tag',
    # Selling semantics
    'sell': 'sale.order.line', 'selling': 'sale.order.line', 'sold': 'sale.order.line', 'bestseller': 'sale.order.line',
    # eLearning
    'course': 'slide.channel', 'courses': 'slide.channel',
    'lesson': 'slide.slide', 'lessons': 'slide.slide',
    'lecture': 'slide.slide', 'lectures': 'slide.slide',
    'slide': 'slide.slide', 'slides': 'slide.slide',
    'content': 'slide.slide', 'contents': 'slide.slide',
    'quiz': 'slide.question', 'quizzes': 'slide.question',
    'question': 'slide.question', 'questions': 'slide.question',
    'certification': 'slide.channel', 'certifications': 'slide.channel',
    'slide tag': 'slide.tag', 'slide tags': 'slide.tag',
    # Purchase (extras)
    'rfq': 'purchase.order', 'rfqs': 'purchase.order',
    'request for quotation': 'purchase.order', 'requests for quotation': 'purchase.order',
    'vendor rfq': 'purchase.order', 'vendor rfqs': 'purchase.order',
    'vendor quotation': 'purchase.order', 'vendor quotations': 'purchase.order',
    # Project Management (extras)
    'milestone': 'project.milestone', 'milestones': 'project.milestone',
    'sprint': 'project.milestone', 'sprints': 'project.milestone',
    'stage': 'project.task.type', 'stages': 'project.task.type',
    # Timesheets
    'timesheet': 'account.analytic.line', 'timesheets': 'account.analytic.line',
    'time entry': 'account.analytic.line', 'time entries': 'account.analytic.line',
    'worklog': 'account.analytic.line', 'worklogs': 'account.analytic.line',
    'timesheet sheet': 'hr.timesheet.sheet', 'timesheet sheets': 'hr.timesheet.sheet',
    # Employee / HR (extras)
    'contract': 'hr.contract', 'contracts': 'hr.contract',
    'department': 'hr.department', 'departments': 'hr.department',
    'job': 'hr.job', 'jobs': 'hr.job', 'position': 'hr.job', 'positions': 'hr.job',
    # Inventory / Logistics (extras)
    'picking': 'stock.picking', 'pickings': 'stock.picking',
    'transfer': 'stock.picking', 'transfers': 'stock.picking',
    'delivery': 'stock.picking', 'deliveries': 'stock.picking',
    'receipt': 'stock.picking', 'receipts': 'stock.picking',
    'lot': 'stock.lot', 'lots': 'stock.lot', 'serial': 'stock.lot', 'serials': 'stock.lot',
    'package': 'stock.package', 'packages': 'stock.package',
    # Time-off / Leave
    'leave': 'hr.leave', 'leaves': 'hr.leave',
    'leave request': 'hr.leave', 'leave requests': 'hr.leave',
    'timeoff': 'hr.leave', 'time off': 'hr.leave',
    'holiday': 'hr.leave', 'holidays': 'hr.leave',
    'vacation': 'hr.leave', 'vacations': 'hr.leave',
    'absence': 'hr.leave', 'absences': 'hr.leave',
    'sick leave': 'hr.leave', 'unpaid leave': 'hr.leave',
    'leave allocation': 'hr.leave.allocation', 'leave allocations': 'hr.leave.allocation',
    'leave type': 'hr.leave.type', 'leave types': 'hr.leave.type',
    # Knowledge Base
    'article': 'knowledge.article', 'articles': 'knowledge.article',
    'page': 'knowledge.article', 'pages': 'knowledge.article',
    'document': 'knowledge.article', 'documents': 'knowledge.article',
    'doc': 'knowledge.article', 'docs': 'knowledge.article',
    'knowledge': 'knowledge.article', 'knowledge base': 'knowledge.article',
    'knowledgebase': 'knowledge.article',
    'space': ['knowledge.channel', 'knowledge.folder'],
    'spaces': ['knowledge.channel', 'knowledge.folder'],
    'workspace': ['knowledge.channel', 'knowledge.folder'],
    'workspaces': ['knowledge.channel', 'knowledge.folder'],
}

class NiyuAIService:
    def __init__(self, env):
        self.env = env

    # (unchanged) _extract_relevant_models(...) and _get_minimal_schema(...)
    def _extract_relevant_models(self, query_text):
        """
        Return a list of model names that are likely relevant to the user query.
        Uses CORE_KEYWORD_MAP_SQL and includes a default core set.
        Filters to models that actually exist in the current registry.
        """
        words = set(re.findall(r'\b\w{3,}\b', (query_text or "").lower()))
        relevant = set()

        for keyword, models_to_add in CORE_KEYWORD_MAP_SQL.items():
            if keyword in words:
                if isinstance(models_to_add, list):
                    for m in models_to_add:
                        if m in self.env:
                            relevant.add(m)
                else:
                    if models_to_add in self.env:
                        relevant.add(models_to_add)

        # Always include some core models (if present) to help joins
        core_defaults = [
            'res.users', 'res.partner', 'res.company',
            'product.product', 'product.template',
            'sale.order'
        ]
        for m in core_defaults:
            if m in self.env:
                relevant.add(m)

        # Fallback: if nothing matched, include a small safe baseline
        if not relevant:
            for m in ('res.partner', 'product.product', 'sale.order'):
                if m in self.env:
                    relevant.add(m)

        return list(relevant)


    def _get_minimal_schema(self, model_names):
        """
        Build a concise schema description for the given models using ir.model.fields.
        Only includes stored fields to keep the prompt small.
        Runs in a separate cursor to avoid interfering with the request tx.
        """
        if not model_names:
            return ""

        from odoo import api, SUPERUSER_ID  # ensure available in case this file moves

        parts = []
        with self.env.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            for model_name in model_names:
                try:
                    model = env[model_name]  # raises KeyError if not installed
                    table = model._table
                    # Only stored fields; cap to a reasonable number to keep prompt size down
                    fields = env['ir.model.fields'].search([
                        ('model', '=', model_name),
                        ('store', '=', True),
                    ], limit=200)
                    lines = []
                    for f in fields:
                        # name (type) with human label
                        lines.append(f"  {f.name} (type: {f.ttype}, label: '{f.field_description}')")
                    if lines:
                        parts.append(f"Table: {table} (Model: {model_name}):\n" + "\n".join(lines))
                except Exception as e:
                    _logger.warning("Schema build skipped for %s: %s", model_name, e)

        return "\n\n".join(parts)


    def _pack_caps_and_hints(self, ui_capabilities=None, odoo_hints=None):
        caps = ui_capabilities or {}
        hints = odoo_hints or {}
        caps_str = json.dumps(caps, indent=2, ensure_ascii=False) if caps else "{}"
        hints_str = json.dumps(hints, indent=2, ensure_ascii=False) if hints else "{}"
        return caps_str, hints_str

    def _get_system_prompt(self, schema_str, dashboard_context_str=None,
                           ui_capabilities=None, odoo_hints=None):
        caps_str, hints_str = self._pack_caps_and_hints(ui_capabilities, odoo_hints)
        context_block = ""
        if dashboard_context_str:
            context_block = f"""
--- CURRENT DASHBOARD CONTEXT ---
{dashboard_context_str}
"""

        return (
    "You are an Odoo analytics spec-writer. Convert the user's request into "
    "a STRICT JSON spec of widgets + SQL datasets only.\n"
    "--- RULES ---\n"
    "1) Use only the provided schema tables/fields; don't invent names.\n"
    "2) Output MUST be valid JSON (no prose) matching the structure below.\n"
    "3) For sales: filter sale_order.state IN ('sale','done').\n"
    "4) Join for human-friendly names (e.g., product_template.name via product_product.product_tmpl_id).\n"
    "5) KPIs MUST return a single row with TWO numeric columns exactly named 'value' (current) and 'previous' (previous period). "
    "   - For 'MTD' compare to previous *month-to-date*.\n"
    "   - For 'This month' compare to last month.\n"
    "   - For 'YTD' compare to prior year-to-date.\n"
    "If a KPI has no meaningful comparison (e.g., “Total sales (all-time)”, “AOV” without a timeframe), still return a single row but set previous = NULL.\n"
    "   Use one SELECT with CASE expressions or CROSS JOIN subqueries; do not emit two independent queries.\n"
    "6) Comparative asks (e.g., this year vs last year) -> ONE widget with MULTIPLE datasets (for charts) OR a KPI with value/previous.\n"
    "7) Each dataset must have a descriptive 'name' and a complete SELECT.\n"
    "8) Use company filter placeholder: (SELECT id FROM res_company LIMIT 1).\n"
    "9) Respect UI capabilities and only choose supported widget types.\n"
    "10) Salesperson name: join res_users (ru) to res_partner (rp) on ru.partner_id = rp.id; "
    "select COALESCE(rp.name, ru.login) AS salesperson; DO NOT use ru.name.\n"
    "--- KPI SQL EXAMPLES (copy the pattern) ---\n"
    "• Booked Sales (MTD vs prev MTD):\n"
    "SELECT\n"
    "  COALESCE(SUM(CASE WHEN date_trunc('month', so.date_order) = date_trunc('month', CURRENT_DATE) THEN sol.price_total END), 0) AS value,\n"
    "  COALESCE(SUM(CASE WHEN date_trunc('month', so.date_order) = date_trunc('month', CURRENT_DATE - INTERVAL '1 month') THEN sol.price_total END), 0) AS previous\n"
    "FROM sale_order_line sol\n"
    "JOIN sale_order so ON so.id = sol.order_id\n"
    "WHERE so.state IN ('sale','done') AND so.company_id = (SELECT id FROM res_company LIMIT 1);\n"
    "• Confirmed Orders Count (MTD vs prev MTD):\n"
    "SELECT\n"
    "  COALESCE(COUNT(*) FILTER (WHERE date_trunc('month', so.date_order) = date_trunc('month', CURRENT_DATE)), 0) AS value,\n"
    "  COALESCE(COUNT(*) FILTER (WHERE date_trunc('month', so.date_order) = date_trunc('month', CURRENT_DATE - INTERVAL '1 month')), 0) AS previous\n"
    "FROM sale_order so\n"
    "WHERE so.state IN ('sale','done') AND so.company_id = (SELECT id FROM res_company LIMIT 1);\n"
    f"{context_block}"
    "--- UI CAPABILITIES (use only these types) ---\n"
    f"{caps_str}\n"
    "--- ODOO HINTS ---\n"
    f"{hints_str}\n"
    "--- PROVIDED SCHEMA ---\n"
    f"{schema_str}\n"
    "--- RESPONSE JSON STRUCTURE ---\n"
    "{\n"
    "  \"widgets\": [\n"
    "    {\n"
    "      \"name\": \"Short, human title\",\n"
    "      \"prompt\": \"Original user prompt (verbatim)\",\n"
    "      \"summary\": \"One-line explanation of the chart/KPI\",\n"
    "      \"widget_class\": \"kpi\" | \"chart\",\n"
    "      \"widget_type\": \"bar\" | \"line\" | \"pie\" | \"multi-bar\" | \"multi-line\" | \"table\",\n"
    "      \"datasets\": [\n"
    "        {\"name\": \"Dataset label\", \"sql_query\": \"SELECT ...\"}\n"
    "      ]\n"
    "    }\n"
    "  ]\n"
    "}"
)


    def _call_model(self, client, model, system_prompt, user_prompt, max_output_tokens=1200):
        return client.chat.completions.create(
            model=model,
            temperature=0.0,            # keep it deterministic
            top_p=1,
            seed=42,                    # reduce jitter across calls
            response_format={"type": "json_object"},
            max_tokens=max_output_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )

    def _spec_is_valid(self, spec, supported_types=None):
        if not isinstance(spec, dict): return False
        widgets = spec.get("widgets")
        if not isinstance(widgets, list) or not widgets: return False
        for w in widgets:
            if w.get("widget_class") not in ("kpi", "chart"): return False
            if w.get("widget_class") == "chart":
                wt = (w.get("widget_type") or "").lower()
                if supported_types and wt not in supported_types:
                    return False
            dsets = w.get("datasets") or []
            if not isinstance(dsets, list) or not dsets: return False
            for ds in dsets:
                if not ds.get("sql_query") or not isinstance(ds["sql_query"], str):
                    return False
        return True

    def generate_specs(self, prompt, dashboard_context=None, odoo_hints=None, ui_capabilities=None):
        """
        Generate widget specs with a mini-first, auto-upgrade fallback.
        Models are configurable via system params:
          - niyu_ai_analytics.openai_model_primary   (default: 'o4-mini')
          - niyu_ai_analytics.openai_model_fallback  (default: 'gpt-4o')
          - niyu_ai_analytics.openai_max_output      (default: '1200')
        """
        params = self.env['ir.config_parameter'].sudo()
        api_key = params.get_param("niyu_ai_analytics.openai_api_key")
        if not api_key:
            raise ValueError("OpenAI API key missing (niyu_ai_analytics.openai_api_key).")

        primary_model  = params.get_param("niyu_ai_analytics.openai_model_primary", "o4-mini")
        fallback_model = params.get_param("niyu_ai_analytics.openai_model_fallback", "gpt-4o")
        max_out = int(params.get_param("niyu_ai_analytics.openai_max_output", "1200") or 1200)

        # 1) Build minimal context
        relevant_models = self._extract_relevant_models(prompt)
        schema_str = self._get_minimal_schema(relevant_models)
        context_str = json.dumps(dashboard_context, indent=2) if dashboard_context else None

        # 2) Prompts
        system_prompt = self._get_system_prompt(schema_str, context_str, ui_capabilities, odoo_hints)
        user_prompt = f"USER PROMPT: \"{prompt}\"\n\nGenerate the JSON specification now."

        supported_types = None
        if ui_capabilities and isinstance(ui_capabilities.get("widget_types"), list):
            supported_types = [t.lower() for t in ui_capabilities["widget_types"]]

        client = OpenAI(api_key=api_key)

        # 3) Try primary (mini) first
        try:
            resp = self._call_model(client, primary_model, system_prompt, user_prompt, max_output_tokens=max_out)
            raw = resp.choices[0].message.content
            spec = json.loads(raw)
            if not self._spec_is_valid(spec, supported_types):
                raise ValueError("Mini model returned an invalid or underspecified spec.")
            _logger.info("AI spec generated with %s", primary_model)
            return spec
        except Exception as e_primary:
            _logger.warning("Primary model '%s' failed or produced invalid spec: %s", primary_model, e_primary)

        # 4) Fallback to higher-quality 4o
        try:
            resp = self._call_model(client, fallback_model, system_prompt, user_prompt, max_output_tokens=max_out)
            raw = resp.choices[0].message.content
            spec = json.loads(raw)
            if not self._spec_is_valid(spec, supported_types):
                raise ValueError("Fallback model returned an invalid spec.")
            _logger.info("AI spec generated with %s (fallback)", fallback_model)
            return spec
        except Exception as e_fallback:
            _logger.error("Fallback model '%s' also failed: %s", fallback_model, e_fallback)
            raise RuntimeError(f"Failed to communicate with the AI service. Details: {e_fallback}")