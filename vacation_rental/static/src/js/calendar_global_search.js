/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { CalendarModel } from "@web/views/calendar/calendar_model";
import { CalendarController } from "@web/views/calendar/calendar_controller";
import { useService } from "@web/core/utils/hooks";
import { onMounted, onWillUnmount } from "@odoo/owl";

console.log("[CalendarSearch] Module loaded successfully ✓");

// ---------------------------------------------------------------------------
// Helper functions (unchanged)
// ---------------------------------------------------------------------------
function hasUserSearchTerms(domain) {
    if (!domain || domain.length === 0) return false;
    for (const leaf of domain) {
        if (!Array.isArray(leaf)) continue;
        const [field, operator] = leaf;
        const isDateRangeFilter = (field === "date_from" || field === "date_to") &&
                                  (operator === ">=" || operator === "<=" || operator === ">" || operator === "<");
        if (!isDateRangeFilter) return true;
    }
    return false;
}

function stripDateRangeLeaves(domain) {
    if (!domain || domain.length === 0) return [];
    const result = [];
    for (const node of domain) {
        if (node === "&" || node === "|" || node === "!") {
            result.push(node);
        } else if (Array.isArray(node) && node.length === 3) {
            const [field, operator] = node;
            const isDateRangeFilter = (field === "date_from" || field === "date_to") &&
                                      (operator === ">=" || operator === "<=" || operator === ">" || operator === "<");
            if (!isDateRangeFilter) result.push(node);
        } else {
            result.push(node);
        }
    }
    while (result.length > 0 && ["&", "|", "!"].includes(result[result.length - 1])) {
        result.pop();
    }
    return result;
}

// ---------------------------------------------------------------------------
// Patch CalendarModel
// ---------------------------------------------------------------------------
patch(CalendarModel.prototype, {
    async load(params) {
        const domain = params?.domain ?? this.domain ?? [];
        const isRecursiveCall = this._autoNavigateDisabled;

        if (!isRecursiveCall && hasUserSearchTerms(domain)) {
            const globalSearchDomain = stripDateRangeLeaves(domain);
            console.log("[CalendarSearch] Global search domain:", JSON.stringify(globalSearchDomain));
            const globalParams = { ...(params || {}), domain: globalSearchDomain };
            const result = await super.load(globalParams);
            await this._navigateToMatchingMonth(globalSearchDomain);
            return result;
        }
        return super.load(...arguments);
    },

    async _navigateToMatchingMonth(globalSearchDomain) {
        if (this._navigating) return;
        this._navigating = true;
        try {
            const orm = this.orm || (this.env?.services?.orm);
            if (!orm) {
                console.warn("[CalendarSearch] ORM service not found");
                return;
            }

            const modelName = this.resModel;
            if (!modelName) {
                console.warn("[CalendarSearch] No resModel found");
                return;
            }

            // Find earliest matching record
            const results = await orm.searchRead(
                modelName,
                globalSearchDomain,
                ["date_from"],
                { limit: 1, order: "date_from asc" }
            );
            if (!results?.length) return;

            const dateStr = results[0].date_from;
            if (!dateStr) return;

            // Get the luxon constructor from the model's current date
            const currentDate = this.data?.date || this.date;
            if (!currentDate || typeof currentDate.constructor !== 'function') {
                console.warn("[CalendarSearch] No valid date object on model");
                return;
            }
            const LuxonDateTime = currentDate.constructor;

            // Create target date using same luxon constructor
            let targetDate = LuxonDateTime.fromISO(dateStr.replace(" ", "T"));
            if (!targetDate.isValid) {
                targetDate = LuxonDateTime.fromJSDate(new Date(dateStr.replace(" ", "T")));
            }
            if (!targetDate.isValid) return;

            // Compare months
            if (currentDate.hasSame(targetDate, "month")) {
                console.log("[CalendarSearch] Already on target month");
                return;
            }

            console.log("[CalendarSearch] Navigating to", targetDate.toFormat("yyyy-MM-dd"));

            this._autoNavigateDisabled = true;
            await this.load({ date: targetDate, domain: globalSearchDomain });
            this._autoNavigateDisabled = false;
        } catch (error) {
            console.error("[CalendarSearch] Navigation error:", error);
        } finally {
            this._navigating = false;
        }
    },
});

// ---------------------------------------------------------------------------
// Patch CalendarController – inject ORM
// ---------------------------------------------------------------------------
patch(CalendarController.prototype, {
    setup() {
        super.setup();
        const ormService = useService("orm");

        onMounted(() => {
            if (this.model && !this.model.orm) {
                this.model.orm = ormService;
                console.log("[CalendarSearch] ORM injected into model");
            }
        });

        onWillUnmount(() => {
            if (this.model) this.model.orm = null;
        });
    },
});