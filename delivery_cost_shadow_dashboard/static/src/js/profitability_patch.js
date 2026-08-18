/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { formatFloat } from "@web/views/fields/formatters";
import { getCurrency } from "@web/core/currency";
import { onMounted, onPatched, onWillRender, onRendered } from "@odoo/owl";
import { ProjectRightSidePanel } from "@project/components/project_right_side_panel/project_right_side_panel";

// ================================================================
// SET DEBUG TO FALSE TO DISABLE LOGS
// ================================================================
const DEBUG = false;

// ================================================================
// LOGGING HELPER
// ================================================================
function log(...args) {
    if (DEBUG) console.log("[DCSD]", ...args);
}

// ================================================================
// CONSTANTS
// ================================================================
const SUBTOTAL_MAP = {
    "__subtotal__goods": "Material Cost",
    "__subtotal__service": "Service Cost",
};
const PROFIT_MAP = {
    "__profit__goods": "Margin Profit",
    "__profit__service": "Service Profit",
};

const BOLD_NAMES = Object.values(SUBTOTAL_MAP);
const PROFIT_NAMES = Object.values(PROFIT_MAP);
const TIMESHEET_IDS = ["billable_fixed", "billable_time", "non_billable"];

// ================================================================
// GLOBAL STATE
// ================================================================
let _isFullScreenApplied = false;

// ================================================================
// SAFE DOM QUERY
// ================================================================
function safeQuerySelector(selector, context = document) {
    try {
        return context.querySelector(selector);
    } catch (error) {
        return null;
    }
}

function safeQuerySelectorAll(selector, context = document) {
    try {
        return context.querySelectorAll(selector) || [];
    } catch (error) {
        return [];
    }
}

// ================================================================
// GET CURRENCY SYMBOL
// ================================================================
function getCurrencySymbol(currencyId) {
    try {
        const currency = getCurrency(currencyId);
        if (currency && currency.symbol) {
            return currency.symbol;
        }
    } catch (e) {
        // Silent fail
    }
    return '$';
}

// ================================================================
// FORMAT CURRENCY
// ================================================================
function formatCurrency(value, currencyId = null) {
    const numValue = parseFloat(value) || 0;
    const isNegative = numValue < 0;
    const absValue = Math.abs(numValue);

    let formatted;
    try {
        formatted = formatFloat(absValue, { digits: [false, 2] });
    } catch (error) {
        formatted = absValue.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    }

    const symbol = currencyId ? getCurrencySymbol(currencyId) : '$';

    if (isNegative) {
        return `${symbol} -${formatted}`;
    }
    return `${symbol} ${formatted}`;
}

// ================================================================
// GET SERVICE REVENUE
// ================================================================
function getServiceRevenue(revenuesData) {
    if (!revenuesData || !Array.isArray(revenuesData)) {
        return null;
    }

    let total = 0.0;
    let found = false;
    for (const row of revenuesData) {
        if (row && row.id && TIMESHEET_IDS.includes(row.id)) {
            total += (row.to_invoice || 0) + (row.invoiced || 0);
            found = true;
        }
    }
    return found ? total : null;
}

// ================================================================
// TRANSFORM COSTS DATA
// ================================================================
function transformCostsData(costsData, serviceRevenue = null, jobType = null, currencyId = null) {
    log("=== transformCostsData START ===");
    log("jobType:", jobType);

    if (!costsData || !Array.isArray(costsData) || costsData.length === 0) {
        return [];
    }

    const validRows = costsData.filter(r => r && typeof r === 'object');
    if (validRows.length === 0) {
        return [];
    }

    // ================================================================
    // STEP 1: Find existing Service Cost and Profit rows from Python
    // ================================================================
    let existingServiceCostRow = null;
    let existingServiceProfitRow = null;
    let pythonServiceCost = null;
    let pythonServiceProfit = null;

    for (const row of validRows) {
        if (row.id === "Service Cost" || row.id === "__subtotal__service") {
            existingServiceCostRow = row;
            pythonServiceCost = row.billed || 0;
            log("Found Python Service Cost:", pythonServiceCost);
        }
        if (row.id === "Service Profit" || row.id === "__profit__service") {
            existingServiceProfitRow = row;
            pythonServiceProfit = row.billed || 0;
            log("Found Python Service Profit:", pythonServiceProfit);
        }
    }

    // ================================================================
    // STEP 2: Build rows without existing service rows
    // ================================================================
    const rows = validRows
        .filter(r => r && r.id !== "materials")
        .map(r => {
            if (!r.id) return null;
            if (SUBTOTAL_MAP[r.id]) {
                return { ...r, id: SUBTOTAL_MAP[r.id], name: SUBTOTAL_MAP[r.id] };
            }
            if (PROFIT_MAP[r.id]) {
                return { ...r, id: PROFIT_MAP[r.id], name: PROFIT_MAP[r.id] };
            }
            return r;
        })
        .filter(r => r !== null);

    if (rows.length === 0) {
        return [];
    }

    const isTimesheetRow = (r) => r && r.id && TIMESHEET_IDS.includes(r.id);
    const isServiceItemRow = (r) => r && r.id && typeof r.id === "string" && r.id.startsWith("Service:");

    const timesheetRows = rows.filter(isTimesheetRow);
    const serviceItemRows = rows.filter(isServiceItemRow);

    // Calculate sums
    let timesheetBilled = 0;
    for (const row of timesheetRows) {
        timesheetBilled += (row.billed || 0);
    }

    let serviceItemsBilled = 0;
    for (const row of serviceItemRows) {
        serviceItemsBilled += (row.billed || 0);
    }

    const hasTimesheet = timesheetRows.some(row => (row.billed || 0) !== 0);

    let svcRevenue = serviceRevenue;
    if (svcRevenue === null || svcRevenue === undefined) {
        svcRevenue = 0;
        if (hasTimesheet) {
            for (const row of rows) {
                if (row && row.id && TIMESHEET_IDS.includes(row.id)) {
                    svcRevenue += (row.to_invoice || 0) + (row.invoiced || 0);
                }
            }
        }
    }

    log("timesheetBilled:", timesheetBilled);
    log("serviceItemsBilled:", serviceItemsBilled);
    log("hasTimesheet:", hasTimesheet);
    log("svcRevenue:", svcRevenue);

    // ================================================================
    // STEP 3: Calculate Service Cost and Profit
    // ================================================================
    let serviceCostBilled;
    let serviceProfitBilled;

    const isTimeMaterial = (jobType === 'Nacalculatie');
    log("isTimeMaterial:", isTimeMaterial);

    if (isTimeMaterial) {
        // TIME & MATERIAL: Use Python values if available, otherwise calculate
        log("=== T&M BRANCH ===");

        if (pythonServiceCost !== null) {
            // Use Python's calculated value (already correct for T&M)
            serviceCostBilled = pythonServiceCost;
            log("Using Python Service Cost for T&M:", serviceCostBilled);
        } else {
            // Fallback calculation
            serviceCostBilled = hasTimesheet ? timesheetBilled : 0;
            log("Calculated Service Cost (fallback):", serviceCostBilled);
        }

        if (pythonServiceProfit !== null) {
            serviceProfitBilled = pythonServiceProfit;
            log("Using Python Service Profit for T&M:", serviceProfitBilled);
        } else {
            serviceProfitBilled = svcRevenue + serviceCostBilled;
            log("Calculated Service Profit (fallback):", serviceProfitBilled);
        }
    } else {
        // FIXED PRICE
        log("=== FIXED PRICE BRANCH ===");

        if (hasTimesheet) {
            serviceCostBilled = timesheetBilled;
            serviceProfitBilled = svcRevenue + serviceCostBilled;
        } else {
            serviceCostBilled = serviceItemsBilled;
            serviceProfitBilled = serviceCostBilled;
        }
        log("Fixed Price - cost:", serviceCostBilled, "profit:", serviceProfitBilled);
    }

    log("FINAL serviceCostBilled:", serviceCostBilled);
    log("FINAL serviceProfitBilled:", serviceProfitBilled);

    // ================================================================
    // STEP 4: Build result array
    // ================================================================
    const remaining = rows.filter(r =>
        r && r.id &&
        !isTimesheetRow(r) &&
        r.id !== "Service Cost" &&
        r.id !== "Service Profit" &&
        r.id !== "__subtotal__service" &&
        r.id !== "__profit__service"
    );

    const result = [];

    for (const row of remaining) {
        result.push(row);
        if (row && row.id === "Margin Profit") {
            // Add timesheet rows after Margin Profit
            result.push(...timesheetRows);
        }
    }

    // ================================================================
    // STEP 5: ALWAYS add Service Cost row
    // ================================================================
    // IMPORTANT: Use plain string ID, not __subtotal__service
    // This prevents Odoo from hiding the row
    result.push({
        id: "Service Cost",
        name: "Service Cost",
        model: false,
        billed: serviceCostBilled,
        to_bill: 0.0,
        currency_id: currencyId,
        is_subtotal: true,
    });

    // ALWAYS add Service Profit row
    result.push({
        id: "Service Profit",
        name: "Service Profit",
        model: false,
        billed: serviceProfitBilled,
        to_bill: 0.0,
        currency_id: currencyId,
        is_profit: true,
    });

    log("Result Service Cost:", serviceCostBilled);
    log("Result Service Profit:", serviceProfitBilled);
    log("=== transformCostsData END ===");

    return result;
}

// ================================================================
// APPLY FULL SCREEN
// ================================================================
function applyFullScreenImmediate() {
    try {
        const rightPanel = safeQuerySelector(".o_rightpanel");
        if (!rightPanel) return false;

        const parent = rightPanel.parentElement;
        if (!parent) return false;

        if (!document.contains(rightPanel)) return false;

        Array.from(parent.children).forEach((child) => {
            if (child !== rightPanel && child.parentElement === parent) {
                child.style.display = "none";
                child.style.visibility = "hidden";
                child.style.width = "0";
                child.style.minWidth = "0";
                child.style.flex = "0 0 0";
                child.style.overflow = "hidden";
                child.style.margin = "0";
                child.style.padding = "0";
            }
        });

        rightPanel.style.width = "100%";
        rightPanel.style.maxWidth = "100%";
        rightPanel.style.minWidth = "0";
        rightPanel.style.flex = "1 1 100%";
        rightPanel.style.borderLeft = "none";
        rightPanel.style.paddingLeft = "16px";
        rightPanel.style.paddingRight = "16px";
        rightPanel.style.boxSizing = "border-box";
        rightPanel.style.display = "block";

        parent.style.display = "flex";
        parent.style.flexDirection = "row";
        parent.style.width = "100%";
        parent.style.maxWidth = "100%";

        void rightPanel.offsetHeight;
        _isFullScreenApplied = true;
        return true;
    } catch (error) {
        return false;
    }
}

// ================================================================
// APPLY ROW STYLES
// ================================================================
function applyRowStylesImmediate() {
    try {
        const tables = safeQuerySelectorAll("table tbody");
        if (tables.length === 0) return;

        tables.forEach((tbody) => {
            if (!tbody || !tbody.parentElement) return;

            const rows = safeQuerySelectorAll("tr", tbody);
            rows.forEach((tr) => {
                if (!tr || !tr.firstChild) return;

                const firstTd = tr.querySelector("td:first-child");
                if (!firstTd) return;

                const label = firstTd.textContent?.trim();
                if (!label) return;

                if (BOLD_NAMES.includes(label)) {
                    tr.classList.add("dcsd-subtotal-row");
                    tr.classList.remove("dcsd-profit-row");
                } else if (PROFIT_NAMES.includes(label)) {
                    tr.classList.add("dcsd-profit-row");
                    tr.classList.remove("dcsd-subtotal-row");

                    const cells = safeQuerySelectorAll("td", tr);
                    cells.forEach(td => {
                        const raw = td.textContent.replace(/[^\d.\-]/g, "");
                        const num = parseFloat(raw);
                        if (!isNaN(num)) {
                            td.style.color = num < 0 ? "#dc3545" : "#198754";
                            td.style.fontWeight = "700";
                        }
                    });
                }
            });
        });
    } catch (error) {
        // Silent fail
    }
}

// ================================================================
// INJECT CSS STYLES
// ================================================================
function injectStyles() {
    if (document.getElementById("dcsd-subtotal-style")) return;

    try {
        const style = document.createElement("style");
        style.id = "dcsd-subtotal-style";
        style.textContent = `
            .dcsd-subtotal-row td {
                font-weight: 700 !important;
                background-color: transparent !important;
                border-top: 1px solid #dee2e6 !important;
            }
            .dcsd-profit-row td {
                font-weight: 700 !important;
                background-color: #f0fdf4 !important;
                border-bottom: 2px solid #dee2e6 !important;
            }
            .o_rightpanel {
                transition: none !important;
            }
        `;
        document.head.appendChild(style);
    } catch (error) {
        // Silent fail
    }
}

// ================================================================
// PATCH ODOO COMPONENT
// ================================================================
patch(ProjectRightSidePanel.prototype, {

    async loadData() {
        try {
            const result = await super.loadData(...arguments);

            const stateData = this.state?.data;
            if (!stateData) {
                return result;
            }

            // Find profitability key
            const profKey = Object.keys(stateData).find(k => {
                const v = stateData[k];
                return v && typeof v === 'object' && (v.costs || v.revenues);
            });

            if (profKey && stateData[profKey]) {
                const prof = stateData[profKey];

                // Get job type from Python data
                let jobType = 'Offerte';

                if (prof._jobType) {
                    jobType = prof._jobType;
                } else if (stateData._jobType) {
                    jobType = stateData._jobType;
                } else {
                    for (const key of Object.keys(stateData)) {
                        const val = stateData[key];
                        if (val && typeof val === 'object' && val._jobType) {
                            jobType = val._jobType;
                            break;
                        }
                    }
                }

                // Transform costs data
                if (prof && prof.costs && prof.costs.data && Array.isArray(prof.costs.data)) {
                    const serviceRevenue = getServiceRevenue(prof.revenues?.data);

                    let currencyId = null;
                    if (prof.revenues?.data?.length > 0) {
                        currencyId = prof.revenues.data[0]?.currency_id;
                    }
                    if (!currencyId && prof.costs?.data?.length > 0) {
                        currencyId = prof.costs.data[0]?.currency_id;
                    }

                    const transformed = transformCostsData(prof.costs.data, serviceRevenue, jobType, currencyId);
                    prof.costs.data = transformed;
                }
            }

            setTimeout(() => {
                applyFullScreenImmediate();
                applyRowStylesImmediate();
            }, 0);

            return result;
        } catch (error) {
            return await super.loadData(...arguments);
        }
    },

    setup() {
        try {
            super.setup(...arguments);

            injectStyles();

            onMounted(() => {
                applyFullScreenImmediate();
                applyRowStylesImmediate();
            });

            onWillRender(() => {
                applyFullScreenImmediate();
            });

            onRendered(() => {
                applyFullScreenImmediate();
                applyRowStylesImmediate();
            });

            onPatched(() => {
                applyFullScreenImmediate();
                applyRowStylesImmediate();
            });
        } catch (error) {
            super.setup(...arguments);
        }
    },
});