/** @odoo-module **/

import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component, useService } from "@odoo/owl";

class CopyUrlField extends Component {
  static template = "niyu_ai_analytics.CopyUrlField";
  static props = { ...standardFieldProps };

  setup() {
    this.notification = useService("notification");
  }

  get value() {
    // in 17/18, this is the canonical way to read the current field value
    return this.props.record.data[this.props.name];
  }

  async onCopy() {
    const text = this.value || "";
    try {
      await navigator.clipboard.writeText(text);
      this.notification.add("Link copied", { type: "success" });
    } catch (e) {
      this.notification.add("Failed to copy", { type: "danger" });
      console.error("Clipboard error:", e);
    }
  }
}

registry.category("fields").add("copy_url", CopyUrlField);
export default CopyUrlField;
