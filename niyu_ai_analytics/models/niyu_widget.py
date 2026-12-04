# models/niyu_widget.py
from odoo import models, fields

class NiyuWidget(models.Model):
    _name = 'niyu.widget'
    _description = 'Niyu Dashboard Widget'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    dashboard_id = fields.Many2one('niyu.dashboard', string='Dashboard', required=True, ondelete='cascade', index=True)
    name = fields.Char(string='Title', required=True)  # <-- LLM-generated title
    prompt = fields.Text(string='Original Prompt')     # <-- user's raw query
    summary = fields.Text(string='One-line Summary')   # <-- LLM-generated short explainer

    widget_class = fields.Selection(
        selection=[('kpi', 'KPI'), ('chart', 'Chart')],
        string='Class', required=True
    )
    widget_type = fields.Selection(
        selection=[
            ('bar', 'Bar'),
            ('line', 'Line/Area'),
            ('pie', 'Pie/Donut'),
            ('multi-bar', 'Multi-Bar'),
            ('multi-line', 'Multi-Line'),
            # ('map', 'Map'),
            ('table', 'Table'),
            # ('bubble', 'Bubble'),
        ],
        string='Chart Type',
    )
    dataset_ids = fields.One2many('niyu.dataset', 'widget_id', string='Datasets')

    layout_json = fields.Json(
        string='Layout Information',
        default=dict,
        help="Stores the position and size (x, y, w, h) from the React grid layout."
    )
