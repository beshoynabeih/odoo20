/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState, onWillStart } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { rpc } from "@web/core/network/rpc";

import { WidgetCanvas } from "./components/widget_canvas/widget_canvas";
import { WidgetInspector } from "./components/widget_inspector/widget_inspector";
import { AIPromptBar } from "./components/ai_prompt_bar/ai_prompt_bar";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

class BuilderStudio extends Component {
    static template = "niyu_ai_analytics.BuilderStudio";
    static components = { WidgetCanvas, WidgetInspector, AIPromptBar };

    setup() {
        this.state = useState({ dashboard: undefined, isProcessing: false });

        this.notification = useService("notification");
        this.dialog = useService("dialog");

        this.onSendPrompt   = this.onSendPrompt.bind(this);
        this.onDeleteWidget = this.onDeleteWidget.bind(this);
        this.onUpdateWidget = this.onUpdateWidget.bind(this);
        this.onSaveAndView  = this.onSaveAndView.bind(this);

        onWillStart(async () => {
            // Pull the dashboard_id from the client action’s context
            const ctx = this.props?.action?.context || {};
            const initialId = ctx.dashboard_id || null;

            if (initialId) {
                try {
                    const res = await rpc("/niyu/ai/dashboard_state", { dashboard_id: initialId });
                    if (res?.error) throw new Error(res.error);
                    this.state.dashboard = res.dashboard; // prefill
                } catch (e) {
                    console.error(e);
                    this.notification.add(`Failed to load dashboard: ${e.message || e}`, { type: "danger" });
                }
            } else {
                this.state.dashboard = undefined; // first-time flow still works
            }
        });
    }

    async onSendPrompt(prompt) {
        this.state.isProcessing = true;
        try {
            const dashboardId = this.state.dashboard ? this.state.dashboard.id : null;
            const result = await rpc("/niyu/ai/process_prompt", {
                dashboard_id: dashboardId,
                prompt,
            });
            if (result?.error) throw new Error(result.error);

            this.state.dashboard = result.dashboard;
            this.notification.add("AI analysis complete. Widgets added.", { type: "success" });
        } catch (error) {
            console.error(error);
            this.notification.add(`Error: ${error.message || error}`, { type: "danger" });
        } finally {
            this.state.isProcessing = false;
        }
    }

    async onDeleteWidget(widgetId) {
        const confirmed = await this.dialog.add(ConfirmationDialog, {
            title: "Confirm Deletion",
            body: "Are you sure you want to delete this widget?",
        });
        if (!confirmed) return;

        try {
            const res = await rpc("/niyu/dashboard/delete_widget", { widget_id: widgetId });
            if (res?.error) throw new Error(res.error);

            this.state.dashboard.widgets = this.state.dashboard.widgets.filter((w) => w.id !== widgetId);
            this.notification.add("Widget deleted.", { type: "info" });
        } catch (error) {
            console.error(error);
            this.notification.add(`Error: ${error.message || error}`, { type: "danger" });
        }
    }

    async onUpdateWidget(widgetId, values) {
        try {
            const res = await rpc("/niyu/dashboard/update_widget", {
                widget_id: widgetId,
                values,
            });
            if (res?.error) throw new Error(res.error);

            this.notification.add("Widget updated.", { type: "success" });
        } catch (error) {
            console.error(error);
            this.notification.add(`Error: ${error.message || error}`, { type: "danger" });
        }
    }

    async onSaveAndView() {
        if (!this.state.dashboard?.id) {
            this.notification.add("Please generate a dashboard first.", { type: "warning" });
            return;
        }
        try {
            // Step 1: Set the dashboard state to 'published'
            await rpc(`/web/dataset/call_kw/niyu.dashboard/write`, {
                model: 'niyu.dashboard',
                method: 'write',
                args: [[this.state.dashboard.id], { 'state': 'published' }],
                kwargs: {},
            });

            // Step 2: Trigger the client action to open the showcase view
            this.env.services.action.doAction({
                type: 'ir.actions.client',
                tag: 'niyu_ai_analytics.ReactDashboardWrapper',
                name: `Dashboard - ${this.state.dashboard.name}`,
                context: {
                    dashboard_id: this.state.dashboard.id,
                },
            });

        } catch (error) {
            console.error(error);
            this.notification.add(`Failed to publish dashboard: ${error.message || error}`, { type: "danger" });
        }
    }
}

registry.category("actions").add("niyu_ai_analytics.studio", BuilderStudio);

export { BuilderStudio };
