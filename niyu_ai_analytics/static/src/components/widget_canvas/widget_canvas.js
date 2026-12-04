/** @odoo-module **/

import { Component } from "@odoo/owl";

export class WidgetCanvas extends Component {
    static template = "niyu_ai_analytics.WidgetCanvas";
    static props = {
        dashboard: { type: Object, optional: true },
    };
}
