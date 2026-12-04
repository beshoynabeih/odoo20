/** @odoo-module **/

import { Component, useState } from "@odoo/owl";

export class WidgetInspector extends Component {
    static template = "niyu_ai_analytics.WidgetInspector";
    static props = {
        dashboard: { type: Object, optional: true },
        onDeleteWidget: { type: Function },
        onUpdateWidget: { type: Function },
    };

    setup() {
        this.state = useState({
            expanded: {}, // { widgetId: true/false }
        });

        this.chartTypes = [
            { value: "bar", label: "Bar" },
            { value: "line", label: "Line/Area" },
            { value: "pie", label: "Pie/Donut" },
            { value: "multi-bar", label: "Multi-Bar" },
            { value: "multi-line", label: "Multi-Line" },
            { value: "map", label: "Map" },
            { value: "table", label: "Table" },
            { value: "bubble", label: "Bubble" },
        ];
    }

    toggleExpand(widgetId) {
        this.state.expanded[widgetId] = !this.state.expanded[widgetId];
    }
    
    updateWidget(widget, field, value) {
        widget[field] = value;
        // Simple debounce to avoid spamming the server on every keystroke
        clearTimeout(this.updateTimeout);
        this.updateTimeout = setTimeout(() => {
            this.props.onUpdateWidget(widget.id, { [field]: value });
        }, 500);
    }
}
