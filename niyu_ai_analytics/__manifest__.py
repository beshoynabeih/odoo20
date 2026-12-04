# -*- coding: utf-8 -*-
{
    'name': 'AI Dashboard Builder - Just Ask and Get a Live Dashboard',
    'version': '20.0.1.0.0',
    'category': 'Business Intelligence',
    'summary': 'Build live Odoo dashboards by asking in plain English — no code, no SQL, no setup. Describe the chart or KPI you want and the AI assembles it from your Odoo data: sales, inventory, CRM, invoices, projects, and more. Bring your own OpenAI, Gemini, or Claude key. Results render as interactive charts and tables you can arrange into dashboards inside Odoo.',
    'description': """
        Niyu Dashboard AI provides a revolutionary way to build and view dashboards.
        Leveraging conversational AI, users can describe their data needs in plain
        English to generate, refine, and visualize complex business intelligence reports.

        This module provides the core backend structure for dashboards, widgets,
        and their underlying datasets.
            """,
    'author': 'Niyu Labs',
    'website': 'https://niyulabs.com',  # To be updated
    'license': 'LGPL-3',
    'depends': [
        'base',
        'web',
    ],
    'data': [
        # IMPORTANT: create groups/rules first, then access CSV
        'security/niyu_security.xml',
        'security/ir.model.access.csv',
        'views/niyu_dashboard_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'images': ['static/description/banner.gif'],
    'support': "info@niyulabs.com",
    'live_test_url': 'https://youtu.be/DP6AQtWrV7o?si=jG_jcELRvyw5EpNL',
    'price': 0,
    'currency': 'USD',
    'assets': {
        # backend JS
        'web.assets_backend': [
            # Studio + components (your existing entries)
            'niyu_ai_analytics/static/src/boot.js',
            'niyu_ai_analytics/static/src/studio.js',
            'niyu_ai_analytics/static/src/components/widget_canvas/widget_canvas.js',
            'niyu_ai_analytics/static/src/components/ai_prompt_bar/ai_prompt_bar.js',
            'niyu_ai_analytics/static/src/components/widget_inspector/widget_inspector.js',

            # QWeb compiled at runtime (owl templates for Studio + components)
            'niyu_ai_analytics/static/src/studio.xml',
            'niyu_ai_analytics/static/src/components/widget_canvas/widget_canvas.xml',
            'niyu_ai_analytics/static/src/components/ai_prompt_bar/ai_prompt_bar.xml',
            'niyu_ai_analytics/static/src/components/widget_inspector/widget_inspector.xml',

            # ✅ The external React bundle (global window.NiyuDashboardApp)
            'niyu_ai_analytics/static/lib/shims/process-shim.js',
            'niyu_ai_analytics/static/lib/niyu_dashboard_app/niyu-dashboard-app.js',
            'niyu_ai_analytics/static/lib/niyu_dashboard_app/niyu-dashboard-app.css',


            # ✅ Wrapper logic (register client action)
            'niyu_ai_analytics/static/src/react_dashboard_wrapper/react_dashboard_wrapper.js',
            'niyu_ai_analytics/static/src/react_dashboard_wrapper/react_dashboard_wrapper.xml',
            'niyu_ai_analytics/static/src/scss/react_dashboard_wrapper.scss'

        ],

        # QWeb (must include the wrapper template here or you'll get "Missing template")
        'web.assets_qweb': [
            'niyu_ai_analytics/static/src/react_dashboard_wrapper/react_dashboard_wrapper.xml',
        ],
    },

    'application': True,
    'installable': True,
    'auto_install': False,
    'icon': '/niyu_ai_analytics/static/description/icon.png',
}
