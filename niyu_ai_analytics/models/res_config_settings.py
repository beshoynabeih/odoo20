# -*- coding: utf-8 -*-
from odoo import models, fields

class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Field for storing OpenAI API Key
    openai_api_key = fields.Char(
        string="OpenAI API Key (Niyu AI Analytics)",
        config_parameter="niyu_ai_analytics.openai_api_key"
    )