/** @odoo-module **/
import { registry } from "@web/core/registry";

registry.category("actions").add("vacation_auto_print", async (env, action) => {
    const { report_name, record_id, do_print } = action.params;

    if (do_print) {
        // Create Odoo's default loading overlay (transparent background)
        const loadingOverlay = document.createElement('div');
        loadingOverlay.className = 'o_loading_overlay';
        loadingOverlay.style.cssText = `
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.4);
            z-index: 10000;
            display: flex;
            justify-content: center;
            align-items: center;
        `;

        // Odoo's standard gray spinner without white background
        loadingOverlay.innerHTML = `
            <div class="o_spinner" style="
                width: 40px;
                height: 40px;
                border: 3px solid rgba(0, 0, 0, 0.1);
                border-top-color: #6c757d;
                border-radius: 50%;
                animation: o_spinner_spin 0.8s linear infinite;
            "></div>
        `;

        // Add animation if not exists
        if (!document.querySelector('#odoo_spinner_animation')) {
            const style = document.createElement('style');
            style.id = 'odoo_spinner_animation';
            style.textContent = `
                @keyframes o_spinner_spin {
                    0% { transform: rotate(0deg); }
                    100% { transform: rotate(360deg); }
                }
            `;
            document.head.appendChild(style);
        }

        document.body.appendChild(loadingOverlay);

        // Create hidden iframe
        const iframe = document.createElement('iframe');
        iframe.style.position = 'absolute';
        iframe.style.width = '0';
        iframe.style.height = '0';
        iframe.style.border = 'none';
        iframe.style.visibility = 'hidden';
        document.body.appendChild(iframe);

        // Load PDF in iframe
        const url = `/report/pdf/${report_name}/${record_id}`;

        iframe.onload = () => {
            setTimeout(() => {
                try {
                    iframe.contentWindow.print();

                    // Remove loading overlay after print dialog opens
                    setTimeout(() => {
                        if (loadingOverlay && loadingOverlay.parentNode) {
                            loadingOverlay.parentNode.removeChild(loadingOverlay);
                        }
                    }, 500);

                } catch (e) {
                    console.error('Print error:', e);
                    if (loadingOverlay && loadingOverlay.parentNode) {
                        loadingOverlay.parentNode.removeChild(loadingOverlay);
                    }
                }
            }, 1000);

            // Cleanup iframe
            setTimeout(() => {
                if (iframe && iframe.parentNode) {
                    document.body.removeChild(iframe);
                }
            }, 10000);
        };

        // Handle load error
        iframe.onerror = () => {
            console.error('Failed to load report');
            if (loadingOverlay && loadingOverlay.parentNode) {
                loadingOverlay.parentNode.removeChild(loadingOverlay);
            }
            if (iframe && iframe.parentNode) {
                document.body.removeChild(iframe);
            }
        };

        // Set timeout to remove loading overlay if something goes wrong
        setTimeout(() => {
            if (loadingOverlay && loadingOverlay.parentNode) {
                loadingOverlay.parentNode.removeChild(loadingOverlay);
            }
        }, 15000);

        iframe.src = url;
    }

    // Close wizard, stay on reservation form
    env.services.action.doAction({ type: "ir.actions.act_window_close" });
});