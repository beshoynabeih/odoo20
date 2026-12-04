/** @odoo-module **/

import { Component, useState } from "@odoo/owl";

export class AIPromptBar extends Component {
    static template = "niyu_ai_analytics.AIPromptBar";
    static props = {
        onSendPrompt: { type: Function },
        isProcessing: { type: Boolean },
    };

    setup() {
        this.state = useState({
            prompt: "",
        });
    }

    sendPrompt() {
        if (!this.state.prompt || this.props.isProcessing) {
            return;
        }
        this.props.onSendPrompt(this.state.prompt);
        this.state.prompt = ""; // Clear the input after sending
    }

    onKeyUp(ev) {
        if (ev.key === "Enter") {
            this.sendPrompt();
        }
    }
}