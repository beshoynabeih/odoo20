/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onMounted, onWillUnmount, useRef } from "@odoo/owl";

class ReactDashboardWrapper extends Component {
    static template = "niyu_ai_analytics.ReactDashboardWrapper";
    static props = { "*": { type: true, optional: true } };

    setup() {
        this.root = useRef("root");
        // dashboard_id provided via action context
        this.dashboardId = this.props?.action?.context?.dashboard_id;

        onMounted(() => {
            if (window.NiyuDashboardApp && typeof window.NiyuDashboardApp.mount === "function") {
                window.NiyuDashboardApp.mount({
                    element: this.root.el,
                    // Use relative base — works on any host (window.location.origin)
                    apiBaseUrl: "",
                    dashboardId: this.dashboardId || null,
                });
            } else {
                console.error("NiyuDashboardApp not found. Check assets path / manifest.");
                this.root.el.innerHTML = `
                    <div class="alert alert-danger m-4">
                        <strong>Error:</strong> Dashboard app bundle not loaded.
                    </div>
                `;
            }
        });

        onWillUnmount(() => {
            if (window.NiyuDashboardApp?.unmount) {
                window.NiyuDashboardApp.unmount(this.root.el);
            }
        });
    }
}

registry.category("actions").add("niyu_ai_analytics.ReactDashboardWrapper", ReactDashboardWrapper);
export default ReactDashboardWrapper;
