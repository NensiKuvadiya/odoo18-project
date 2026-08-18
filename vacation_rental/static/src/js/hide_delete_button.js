/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { ListController } from "@web/views/list/list_controller";
import { onMounted, onPatched } from "@odoo/owl";

function isDeveloperMode() {
    const urlParams = new URLSearchParams(window.location.search);

    // Check if debug parameter exists AND has value '1' or is not empty
    const debugParam = urlParams.get('debug');
    const enableDeveloperParam = urlParams.get('enable_developer');

    // Valid debug values: '1', 'true', 'yes', or any non-empty value
    const isValidDebug = debugParam !== null && debugParam !== '' && debugParam !== '0' && debugParam !== 'false';
    const isValidEnableDeveloper = enableDeveloperParam !== null && enableDeveloperParam !== '' && enableDeveloperParam !== '0' && enableDeveloperParam !== 'false';

    // Also check if parameter exists without value (just ?debug)
    const hasDebugParam = urlParams.has('debug') && debugParam === null;
    const hasEnableDeveloper = urlParams.has('enable_developer') && enableDeveloperParam === null;

    const isDebug = isValidDebug || isValidEnableDeveloper || hasDebugParam || hasEnableDeveloper;

    return isDebug;
}

// Function to remove delete button from Control Panel
function removeDeleteFromControlPanel() {
    if (isDeveloperMode()) return;

    // Target the control panel buttons
    const controlPanel = document.querySelector('.o_control_panel');
    if (!controlPanel) {
        return;
    }

    // Find all buttons in control panel
    const buttons = controlPanel.querySelectorAll('button');
    buttons.forEach(btn => {
        // Check by text, title, or aria-label
        if (btn.textContent === 'Delete' ||
            btn.textContent.includes('Delete') ||
            btn.getAttribute('title') === 'Delete' ||
            btn.getAttribute('aria-label') === 'Delete') {
            btn.remove();
            btn.style.display = 'none';
        }
    });

    // Also check the action buttons container
    const actionButtons = document.querySelector('.o_cp_action_buttons');
    if (actionButtons) {
        const delBtns = actionButtons.querySelectorAll('button');
        delBtns.forEach(btn => {
            if (btn.textContent === 'Delete') {
                btn.remove();
            }
        });
    }

    // Check the sidebar (new UI in Odoo 18)
    const sidebar = document.querySelector('.o_cp_sidebar');
    if (sidebar) {
        const delBtns = sidebar.querySelectorAll('button');
        delBtns.forEach(btn => {
            if (btn.textContent === 'Delete') {
                btn.remove();
            }
        });
    }
}

// Function to hide delete from dropdown menus
function removeDeleteFromDropdowns() {
    if (isDeveloperMode()) return;

    // Watch for dynamically added dropdowns
    const dropdowns = document.querySelectorAll('.dropdown-menu');
    dropdowns.forEach(dropdown => {
        const deleteItems = dropdown.querySelectorAll('.dropdown-item');
        deleteItems.forEach(item => {
            if (item.textContent === 'Delete' ||
                item.textContent.includes('Delete') ||
                item.getAttribute('data-key') === 'delete') {
                item.remove();
            }
        });
    });
}

// Main function to remove all delete buttons
function removeAllDeleteButtons() {
    if (isDeveloperMode()) return;

    // Remove from control panel
    removeDeleteFromControlPanel();

    // Remove from dropdowns
    removeDeleteFromDropdowns();

    // Remove by any button with delete class
    const deleteClasses = ['.o_form_button_delete', 'button[name="unlink"]', '.btn-danger'];
    deleteClasses.forEach(selector => {
        const btns = document.querySelectorAll(selector);
        btns.forEach(btn => {
            if (btn.textContent === 'Delete' || btn.textContent.includes('Delete')) {
                btn.remove();
            }
        });
    });
}

// ─────────────────────────────────────────────────────────────────
// FORM CONTROLLER - Main Focus
// ─────────────────────────────────────────────────────────────────
patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);

        // Setup mutation observer to watch for dynamically added buttons
        this._setupObserver();

        onMounted(() => {
            removeAllDeleteButtons();

            // Keep checking every 500ms for dynamically added buttons
            this._interval = setInterval(() => {
                if (!isDeveloperMode()) {
                    removeAllDeleteButtons();
                }
            }, 500);
        });

        onPatched(() => {
            removeAllDeleteButtons();
        });
    },

    _setupObserver() {
        // Watch for DOM changes to catch dynamically added delete buttons
        if (this._observer) return;

        this._observer = new MutationObserver(() => {
            if (!isDeveloperMode()) {
                removeAllDeleteButtons();
            }
        });

        this._observer.observe(document.body, {
            childList: true,
            subtree: true,
            attributes: true,
            attributeFilter: ['class', 'style']
        });
    },

    willUnmount() {
        if (this._interval) clearInterval(this._interval);
        if (this._observer) this._observer.disconnect();
        if (super.willUnmount) super.willUnmount();
    },

    get deleteRecord() {
        if (!isDeveloperMode()) {
            return false;
        }
        return super.deleteRecord;
    },
});

// ─────────────────────────────────────────────────────────────────
// LIST CONTROLLER
// ─────────────────────────────────────────────────────────────────
patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);

        if (!isDeveloperMode()) {
            setTimeout(() => removeAllDeleteButtons(), 100);
        }
    },

    get actionMenuItems() {
        const items = super.actionMenuItems;

        if (!isDeveloperMode() && items && items.other) {
            return {
                ...items,
                other: items.other.filter(item =>
                    item.key !== 'delete' &&
                    item.key !== 'unlink'
                )
            };
        }
        return items;
    },
});

// ─────────────────────────────────────────────────────────────────
// Global watchers
// ─────────────────────────────────────────────────────────────────

// Initial run
setTimeout(() => {
    if (!isDeveloperMode()) {
        removeAllDeleteButtons();
    }
}, 100);

setTimeout(() => {
    if (!isDeveloperMode()) {
        removeAllDeleteButtons();
    }
}, 500);

setTimeout(() => {
    if (!isDeveloperMode()) {
        removeAllDeleteButtons();
    }
}, 1000);

// Watch for URL changes (when navigating between views)
let lastUrl = window.location.href;
setInterval(() => {
    if (window.location.href !== lastUrl) {
        lastUrl = window.location.href;
        setTimeout(() => {
            if (!isDeveloperMode()) {
                removeAllDeleteButtons();
            }
        }, 500);
    }
}, 1000);