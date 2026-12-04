# -*- coding: utf-8 -*-
from odoo import models, fields

class NiyuDataset(models.Model):
    _name = 'niyu.dataset'
    _description = 'Niyu Widget Dataset'
    _order = 'name'

    widget_id = fields.Many2one(
        'niyu.widget',
        string='Widget',
        required=True,
        ondelete='cascade',
        index=True,
    )
    name = fields.Char(
        string='Dataset Name',
        required=True,
        help="e.g., 'Sales 2023'. This will be the label in the chart legend."
    )
    sql_query = fields.Text(
        string='SQL Query',
        required=True,
        help="The raw SQL query to fetch data for this specific dataset."
    )