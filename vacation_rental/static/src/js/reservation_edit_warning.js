/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

patch(FormController.prototype, {
    setup() {
        super.setup();
        this.dialog = useService("dialog");
        this.notification = useService("notification");
    },

    async saveButtonClicked(params = {}) {
        const record = this.model.root;

        // Sirf vacation.reservation model ma check karo
        if (record.resModel !== "vacation.reservation") {
            return super.saveButtonClicked(params);
        }

        const state = record.data.state;
        const lockedStates = ["reserved", "deposit_paid", "paid"];

        // Confirmed reservation che ane changes che?
        if (lockedStates.includes(state) && record.isDirty) {
            // Promise-based confirmation dialog
            return new Promise((resolve) => {
                this.dialog.add(ConfirmationDialog, {
                    title: _t("⚠️ Edit Warning"),
                    body: _t(
                        "This reservation is already CONFIRMED!\n\n" +
                        "Are you sure you want to save these changes?"
                    ),
                    confirmLabel: _t("Yes, Save Changes"),
                    cancelLabel: _t("Cancel"),
                    confirm: async () => {
                        await super.saveButtonClicked(params);
                        this.notification.add(
                            _t("Reservation updated. Changes logged in history."),
                            { type: "warning", sticky: false }
                        );
                        resolve(true);
                    },
                    cancel: () => {
                        resolve(false);
                    },
                });
            });
        }

        // Normal save (draft/cancelled)
        return super.saveButtonClicked(params);
    },
});