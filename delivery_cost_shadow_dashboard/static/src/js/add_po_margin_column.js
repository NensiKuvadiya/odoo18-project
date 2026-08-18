/** @odoo-module **/

import { formatFloat } from "@web/views/fields/formatters";
import { parseMonetary } from "@web/views/fields/parsers";
import { getCurrency } from "@web/core/currency";

// ================================================================
// DEBUG: Enable/disable logs
// ================================================================
const DEBUG = true;

function debugLog(...args) {
    if (DEBUG) {
        console.log("[DCSD]", ...args);
    }
}

// ================================================================
// CACHE: Prevent continuous updates
// ================================================================
let _cachedCurrencyId = null;
let _cachedCurrencySymbol = null;
let _lastValues = {
    grandTotal: null,
    expectedGrandTotal: null,
    toInvoiceGrandTotal: null,
    billedGrandTotal: null
};
let _updateCounter = 0;
let _lastUpdateTime = 0;

// ================================================================
// Helper: Check if Dutch language is active
// ================================================================
function isDutchLanguage() {
    // Check multiple sources for language
    const lang = document.documentElement.lang || '';
    const htmlLang = document.querySelector('html')?.getAttribute('lang') || '';
    const userLang = navigator.language || '';
    const odooLang = window.sessionStorage?.getItem('lang') || '';

    // Check if any of these start with 'nl'
    const isDutch = lang.startsWith('nl') ||
                    htmlLang.startsWith('nl') ||
                    userLang.startsWith('nl') ||
                    odooLang.startsWith('nl');

    debugLog("isDutchLanguage check - lang:", lang, "htmlLang:", htmlLang, "userLang:", userLang, "odooLang:", odooLang, "result:", isDutch);

    // Also check if any cell has € symbol (Dutch currency)
    if (!isDutch) {
        const cells = document.querySelectorAll('.o_rightpanel td, .o_rightpanel th');
        for (const cell of cells) {
            const text = cell.textContent.trim();
            if (text.includes('€')) {
                debugLog("Found € symbol in DOM, setting isDutch true");
                return true;
            }
        }
    }

    return isDutch;
}

// ================================================================
// Helper: Get currency symbol from Odoo (WITH CACHE)
// ================================================================
function getCurrencySymbol(currencyId) {
    debugLog("getCurrencySymbol called with currencyId:", currencyId);

    if (!currencyId) {
        const isDutch = isDutchLanguage();
        debugLog("No currencyId, isDutch:", isDutch);
        if (isDutch) {
            debugLog("Dutch language, defaulting to €");
            return '€';
        }
        debugLog("Defaulting to $");
        return '$';
    }

    if (_cachedCurrencyId === currencyId && _cachedCurrencySymbol) {
        debugLog("Using cached symbol:", _cachedCurrencySymbol);
        return _cachedCurrencySymbol;
    }

    try {
        const currency = getCurrency(currencyId);
        if (currency && currency.symbol) {
            _cachedCurrencyId = currencyId;
            _cachedCurrencySymbol = currency.symbol;
            debugLog("Got currency symbol from Odoo:", currency.symbol);
            return currency.symbol;
        }
    } catch (e) {
        debugLog("Error getting currency:", e);
    }

    const isDutch = isDutchLanguage();
    if (isDutch) {
        debugLog("Fallback to € for Dutch");
        return '€';
    }
    debugLog("Fallback to $");
    return '$';
}

// ================================================================
// Helper: Parse currency cell (Dutch-aware)
// ================================================================
function parseCurrency(value) {
    if (value === undefined || value === null) {
        debugLog("parseCurrency - null/undefined");
        return 0;
    }
    if (typeof value === 'number') {
        debugLog("parseCurrency - number:", value);
        return Number.isFinite(value) ? value : 0;
    }

    const text = String(value).trim();
    if (!text) {
        debugLog("parseCurrency - empty string");
        return 0;
    }

    // Remove currency symbol and spaces
    let cleanText = text.replace(/[^\d.,\-]/g, '');
    debugLog("parseCurrency - input:", text, "clean:", cleanText);

    // ================================================================
    // FIX: Dutch language detection
    // ================================================================
    const isDutch = isDutchLanguage();
    debugLog("parseCurrency - isDutch:", isDutch);

    if (isDutch) {
        // Dutch: 1.234,56 -> 1234.56
        // Remove thousands separators (.) and convert decimal (,) to (.)
        cleanText = cleanText.replace(/\./g, '').replace(',', '.');
        debugLog("parseCurrency - Dutch conversion:", cleanText);
    } else {
        // Check if text contains both . and , (mixed format)
        if (cleanText.includes('.') && cleanText.includes(',')) {
            // If comma is after dot, it's Dutch format
            const lastDot = cleanText.lastIndexOf('.');
            const lastComma = cleanText.lastIndexOf(',');
            if (lastComma > lastDot) {
                // Dutch format
                cleanText = cleanText.replace(/\./g, '').replace(',', '.');
                debugLog("parseCurrency - mixed format Dutch conversion:", cleanText);
            } else {
                // English format
                cleanText = cleanText.replace(/,/g, '');
                debugLog("parseCurrency - mixed format English conversion:", cleanText);
            }
        } else if (cleanText.includes(',')) {
            // Only comma - check if it's decimal or thousands
            const parts = cleanText.split(',');
            if (parts.length === 2 && parts[1].length <= 2 && !parts[0].includes('.')) {
                // Comma is decimal separator
                cleanText = cleanText.replace(',', '.');
                debugLog("parseCurrency - comma as decimal:", cleanText);
            } else {
                // Comma is thousands separator
                cleanText = cleanText.replace(/,/g, '');
                debugLog("parseCurrency - comma as thousands:", cleanText);
            }
        }
    }

    const result = parseFloat(cleanText);
    const finalResult = Number.isFinite(result) ? result : 0;
    debugLog("parseCurrency - result:", finalResult);
    return finalResult;
}

// ================================================================
// Helper: Format currency (Dutch-aware)
// ================================================================
function formatCurrency(value, currencyId = null) {
    const numValue = parseCurrency(value);
    debugLog("formatCurrency - numValue:", numValue);

    const isNegative = numValue < 0;
    const absValue = Math.abs(numValue);

    const isDutch = isDutchLanguage();
    debugLog("formatCurrency - isDutch:", isDutch);

    let formatted;
    try {
        formatted = formatFloat(absValue, { digits: [false, 2] });
        debugLog("formatCurrency - formatFloat result:", formatted);

        // If Dutch, convert dot to comma for decimal
        if (isDutch && formatted && formatted.includes('.')) {
            const parts = formatted.split('.');
            if (parts.length === 2) {
                // Add thousands separators with dots for Dutch
                const intPart = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, '.');
                formatted = `${intPart},${parts[1]}`;
                debugLog("formatCurrency - Dutch formatting:", formatted);
            }
        }
    } catch (error) {
        debugLog("formatCurrency - error:", error);
        if (isDutch) {
            const intPart = Math.floor(absValue).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
            const decPart = (absValue % 1).toFixed(2).substring(2);
            formatted = `${intPart},${decPart}`;
        } else {
            formatted = absValue.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
        }
        debugLog("formatCurrency - fallback result:", formatted);
    }

    const symbol = getCurrencySymbol(currencyId);
    debugLog("formatCurrency - symbol:", symbol);

    if (isNegative) {
        return `${symbol} -${formatted}`;
    }
    return `${symbol} ${formatted}`;
}

// ================================================================
// Helper: Format percentage (Dutch-aware)
// ================================================================
function formatPercent(value, signBasis = value) {
    const sign = signBasis > 0 ? '+' : '';
    const isDutch = isDutchLanguage();
    debugLog("formatPercent - value:", value, "isDutch:", isDutch);

    let formatted;
    try {
        formatted = formatFloat(value, { digits: [false, 1] });
        debugLog("formatPercent - formatFloat result:", formatted);

        // If Dutch, convert dot to comma for decimal
        if (isDutch && formatted && formatted.includes('.')) {
            const parts = formatted.split('.');
            if (parts.length === 2) {
                formatted = `${parts[0]},${parts[1]}`;
                debugLog("formatPercent - Dutch formatting:", formatted);
            }
        }
    } catch (error) {
        debugLog("formatPercent - error:", error);
        if (isDutch) {
            formatted = value.toFixed(1).replace('.', ',');
        } else {
            formatted = value.toFixed(1);
        }
        debugLog("formatPercent - fallback result:", formatted);
    }
    return `${sign}${formatted}%`;
}

// ================================================================
// Get currency ID from profitability data or DOM
// ================================================================
function getCurrencyId() {
    debugLog("getCurrencyId called, cached:", _cachedCurrencyId);

    if (_cachedCurrencyId !== null) {
        debugLog("Returning cached currencyId:", _cachedCurrencyId);
        return _cachedCurrencyId;
    }

    try {
        const profData = window.__odoo_profitability_data;
        debugLog("profData available:", !!profData);

        if (profData) {
            if (profData.revenues && profData.revenues.data) {
                for (const row of profData.revenues.data) {
                    if (row.currency_id) {
                        _cachedCurrencyId = row.currency_id;
                        debugLog("Found currency_id in revenues:", row.currency_id);
                        return row.currency_id;
                    }
                }
            }
            if (profData.costs && profData.costs.data) {
                for (const row of profData.costs.data) {
                    if (row.currency_id) {
                        _cachedCurrencyId = row.currency_id;
                        debugLog("Found currency_id in costs:", row.currency_id);
                        return row.currency_id;
                    }
                }
            }
            if (profData.total && profData.total.currency_id) {
                _cachedCurrencyId = profData.total.currency_id;
                debugLog("Found currency_id in total:", profData.total.currency_id);
                return profData.total.currency_id;
            }
        }

        const isDutch = isDutchLanguage();
        debugLog("isDutch:", isDutch);

        if (isDutch) {
            _cachedCurrencyId = 2; // EUR currency ID
            debugLog("Dutch language, defaulting to EUR (ID: 2)");
            return 2;
        }

        _cachedCurrencyId = null;
        debugLog("No currency_id found");
        return null;
    } catch (error) {
        debugLog("Error getting currency_id:", error);
        return null;
    }
}

// ================================================================
// Function to add PO Margin column
// ================================================================
function addPOMarginColumn() {
    debugLog("=== addPOMarginColumn START ===");
    try {
        const subsections = document.querySelectorAll('.o_rightpanel_subsection');
        debugLog("Found subsections:", subsections.length);

        subsections.forEach((subsection, index) => {
            if (index > 2) return;

            const table = subsection.querySelector('.table');
            if (!table) return;

            if (table.dataset.poMarginAdded) {
                debugLog("PO Margin already added for subsection:", index);
                return;
            }

            const currencyId = getCurrencyId();
            debugLog("Currency ID for subsection:", index, ":", currencyId);

            // Add header
            const headerRow = table.querySelector('thead tr');
            if (headerRow) {
                const th = document.createElement('th');
                th.className = 'text-end po-margin-header';
                th.textContent = 'PO Margin';
                headerRow.insertBefore(th, headerRow.children[1]);
                debugLog("Added PO Margin header to subsection:", index);
            }

            // Add cells to tbody rows
            const bodyRows = table.querySelectorAll('tbody tr');
            debugLog("Body rows count:", bodyRows.length);
            bodyRows.forEach((row) => {
                const td = document.createElement('td');
                td.className = 'text-end align-middle po-margin-cell';
                td.textContent = formatCurrency(0, currencyId);
                row.insertBefore(td, row.children[1]);
            });

            // Add cells to tfoot rows
            const footRows = table.querySelectorAll('tfoot tr');
            debugLog("Foot rows count:", footRows.length);
            footRows.forEach((row) => {
                const td = document.createElement('td');
                td.className = 'text-end align-middle po-margin-footer';
                td.textContent = formatCurrency(0, currencyId);
                row.insertBefore(td, row.children[1]);
            });

            table.dataset.poMarginAdded = 'true';
            debugLog("Added PO Margin column to subsection:", index);
        });
    } catch (error) {
        debugLog("addPOMarginColumn error:", error);
    }
    debugLog("=== addPOMarginColumn END ===");
}

// ================================================================
// Add currency symbol to ALL monetary columns
// ================================================================
function addCurrencyToAllColumns() {
    debugLog("=== addCurrencyToAllColumns START ===");
    try {
        const currencyId = getCurrencyId();
        if (!currencyId) {
            debugLog("No currencyId, skipping");
            return;
        }

        const subsections = document.querySelectorAll('.o_rightpanel_subsection');
        debugLog("Found subsections:", subsections.length);

        subsections.forEach((subsection, index) => {
            if (index === 2) {
                debugLog("Skipping Grand Total section (index 2)");
                return;
            }
            if (index > 1) return;

            const table = subsection.querySelector('.table');
            if (!table) return;

            const allRows = table.querySelectorAll('tr');
            debugLog("Section", index, "rows:", allRows.length);

            allRows.forEach((row) => {
                const cells = row.querySelectorAll('td, th');

                cells.forEach((cell, cellIndex) => {
                    if (cellIndex === 0 || cellIndex === 1) return;

                    const text = cell.textContent.trim();
                    if (!text) return;

                    const numericText = text.replace(/[^\d.,\-]/g, '');
                    if (!numericText) return;

                    const numValue = parseCurrency(numericText);
                    if (isNaN(numValue)) return;

                    const formatted = formatCurrency(numValue, currencyId);

                    const hasSmallTag = cell.querySelector('small');
                    if (hasSmallTag) {
                        const percentText = hasSmallTag.textContent;
                        cell.innerHTML = `${formatted}<br/><small>${percentText}</small>`;
                    } else {
                        cell.textContent = formatted;
                    }

                    cell.style.textAlign = 'right';
                });
            });
        });
    } catch (error) {
        debugLog("addCurrencyToAllColumns error:", error);
    }
    debugLog("=== addCurrencyToAllColumns END ===");
}

// ================================================================
// Update PO Margin values
// ================================================================
function updatePOMarginFromData() {
    debugLog("=== updatePOMarginFromData START ===");
    try {
        const profitabilityData = window.__odoo_profitability_data;
        if (!profitabilityData) {
            debugLog("No profitabilityData");
            return;
        }

        const currencyId = getCurrencyId();
        debugLog("currencyId:", currencyId);

        // ── UPDATE REVENUE ROWS ──────────────────────────────────────
        if (profitabilityData.revenues && profitabilityData.revenues.data) {
            const revData = profitabilityData.revenues.data;
            const subsections = document.querySelectorAll('.o_rightpanel_subsection');

            if (subsections.length >= 1) {
                const revenueTable = subsections[0].querySelector('.table');
                if (revenueTable) {
                    const revenueRows = revenueTable.querySelectorAll('tbody tr');

                    let totalRevenuePoMargin = 0;

                    revenueRows.forEach((row, index) => {
                        const firstCell = row.querySelector('td:first-child');
                        const isSubtotal = firstCell && (
                            firstCell.textContent.trim().includes('Total') ||
                            firstCell.textContent.trim() === 'Revenues'
                        );

                        if (isSubtotal) return;

                        if (index < revData.length) {
                            const revenueData = revData[index];
                            const poMargin = revenueData.po_margin || 0;
                            totalRevenuePoMargin += poMargin;

                            const cells = row.querySelectorAll('td');
                            if (cells.length >= 3) {
                                const poMarginCell = cells[1];
                                if (poMarginCell) {
                                    poMarginCell.textContent = formatCurrency(poMargin, currencyId);
                                    poMarginCell.style.textAlign = 'right';
                                }
                            }
                        }
                    });

                    const footerRow = revenueTable.querySelector('tfoot tr');
                    if (footerRow) {
                        const cells = footerRow.querySelectorAll('td');
                        if (cells.length >= 3) {
                            const poMarginCell = cells[1];
                            if (poMarginCell) {
                                poMarginCell.textContent = formatCurrency(totalRevenuePoMargin, currencyId);
                                poMarginCell.style.fontWeight = 'bold';
                                poMarginCell.style.textAlign = 'right';
                            }
                        }
                    }
                }
            }
        }

        // ── UPDATE COST ROWS ─────────────────────────────────────────
        if (profitabilityData.costs && profitabilityData.costs.data) {
            const costData = profitabilityData.costs.data;
            const subsections = document.querySelectorAll('.o_rightpanel_subsection');

            if (subsections.length >= 2) {
                const costTable = subsections[1].querySelector('.table');
                if (costTable) {
                    const costRows = costTable.querySelectorAll('tbody tr');

                    let goodsTotal = 0;
                    let materialCostExp = 0;
                    let serviceCostVal = 0;

                    const parseCell = (cell) => (cell ? parseCurrency(cell.textContent) : 0);
                    let passedMarginProfit = false;

                    costRows.forEach((row) => {
                        const cells = row.querySelectorAll('td');
                        if (cells.length < 3) return;

                        const rowLabel = cells[0].textContent.trim();
                        const poMarginCell = cells[1];
                        const expectedCell = cells[2];

                        if (rowLabel === 'Margin Profit') {
                            for (let i = 0; i < costData.length; i++) {
                                const item = costData[i];
                                if (item.name === rowLabel) {
                                    const poMargin = item.po_margin || 0;
                                    const rowColor = (item.billed || 0) < 0 ? '#dc3545' : '#198754';
                                    row.querySelectorAll('td').forEach(cell => {
                                        cell.style.color = rowColor;
                                        cell.style.fontWeight = '700';
                                    });
                                    poMarginCell.textContent = formatCurrency(poMargin, currencyId);
                                    poMarginCell.style.textAlign = 'right';
                                    break;
                                }
                            }
                            passedMarginProfit = true;
                            return;
                        }

                        if (rowLabel === 'Material Cost') {
                            materialCostExp = parseCell(expectedCell);
                            poMarginCell.textContent = formatCurrency(goodsTotal, currencyId);
                            poMarginCell.style.fontWeight = 'bold';
                            poMarginCell.style.textAlign = 'right';
                            return;
                        }

                        if (passedMarginProfit || rowLabel.startsWith('Service')) {
                            const expectedVal = parseCell(expectedCell);
                            poMarginCell.textContent = formatCurrency(expectedVal, currencyId);
                            poMarginCell.style.textAlign = 'right';

                            if (rowLabel === 'Service Cost') {
                                serviceCostVal = expectedVal;
                                poMarginCell.style.fontWeight = 'bold';
                            } else if (rowLabel === 'Service Profit') {
                                const rowColor = expectedVal < 0 ? '#dc3545' : '#198754';
                                row.querySelectorAll('td').forEach(cell => {
                                    cell.style.color = rowColor;
                                    cell.style.fontWeight = '700';
                                });
                            }
                            return;
                        }

                        for (let i = 0; i < costData.length; i++) {
                            const item = costData[i];
                            if (item.name === rowLabel || item.id === rowLabel) {
                                const poMarginValue = item.po_margin || 0;
                                poMarginCell.textContent = formatCurrency(poMarginValue, currencyId);
                                poMarginCell.style.textAlign = 'right';
                                goodsTotal += poMarginValue;
                                break;
                            }
                        }
                    });

                    const footerRow = costTable.querySelector('tfoot tr');
                    if (footerRow) {
                        const cells = footerRow.querySelectorAll('td');
                        if (cells.length >= 3) {
                            if (cells[1]) {
                                cells[1].textContent = formatCurrency(goodsTotal + serviceCostVal, currencyId);
                                cells[1].style.fontWeight = 'bold';
                                cells[1].style.textAlign = 'right';
                            }
                            if (cells[2]) {
                                cells[2].textContent = formatCurrency(materialCostExp + serviceCostVal, currencyId);
                                cells[2].style.fontWeight = 'bold';
                                cells[2].style.textAlign = 'right';
                            }
                        }
                    }

                    const mirrorPoMarginToBilled = (row) => {
                        const cells = row.querySelectorAll('td');
                        if (cells.length < 5) return;
                        const poMarginCell = cells[1];
                        const billedCell = cells[cells.length - 1];
                        billedCell.textContent = poMarginCell.textContent;
                        billedCell.style.textAlign = 'right';
                        billedCell.style.color = poMarginCell.style.color;
                        billedCell.style.fontWeight = poMarginCell.style.fontWeight;
                    };
                    costRows.forEach(mirrorPoMarginToBilled);
                    if (footerRow) mirrorPoMarginToBilled(footerRow);
                }
            }
        }

        calculateGrandTotal();
    } catch (error) {
        debugLog("updatePOMarginFromData error:", error);
    }
    debugLog("=== updatePOMarginFromData END ===");
}

// ================================================================
// Calculate Grand Total - Only update when value changes
// ================================================================
function calculateGrandTotal() {
    const now = Date.now();
    _updateCounter++;
    debugLog("=== calculateGrandTotal #" + _updateCounter + " START ===");

    try {
        const subsections = document.querySelectorAll('.o_rightpanel_subsection');

        if (subsections.length < 3) {
            debugLog("Less than 3 subsections, skipping");
            return;
        }

        const currencyId = getCurrencyId();
        debugLog("currencyId:", currencyId);

        // ── Get Revenue Total ──
        const revenueTable = subsections[0].querySelector('.table');
        let revenueTotal = 0;
        let toInvoiceTotal = 0;

        if (revenueTable) {
            const footerRow = revenueTable.querySelector('tfoot tr');
            if (footerRow) {
                const cells = footerRow.querySelectorAll('td');
                debugLog("Revenue footer cells:", cells.length);
                if (cells.length >= 3) {
                    const revenueCell = cells[1];
                    if (revenueCell) {
                        revenueTotal = parseCurrency(revenueCell.textContent);
                        debugLog("Revenue Total:", revenueTotal);
                    }
                    const toInvoiceCell = cells[3];
                    if (toInvoiceCell) {
                        toInvoiceTotal = parseCurrency(toInvoiceCell.textContent);
                        debugLog("To Invoice Total:", toInvoiceTotal);
                    }
                }
            }
        }

        // ── Get Grand Total from Cost Table ──
        const costTable = subsections[1].querySelector('.table');
        let grandTotal = 0;
        let expectedGrandTotal = 0;
        let billedGrandTotal = 0;

        if (costTable) {
            const profitRows = costTable.querySelectorAll('tbody tr');
            debugLog("Cost table profit rows:", profitRows.length);

            profitRows.forEach((row, rowIndex) => {
                const cells = row.querySelectorAll('td');
                if (cells.length < 3) return;
                const label = cells[0].textContent.trim();
                debugLog("Row", rowIndex, "label:", label);

                if (label === 'Margin Profit' || label === 'Service Profit' ||
                    label === 'Winstmarge' || label === 'Servicewinst') {
                    const poVal = parseCurrency(cells[1] ? cells[1].textContent : '');
                    const expVal = parseCurrency(cells[2] ? cells[2].textContent : '');
                    const bilVal = parseCurrency(cells[4] ? cells[4].textContent : '');

                    grandTotal += poVal;
                    expectedGrandTotal += expVal;
                    billedGrandTotal += bilVal;

                    debugLog("Profit row:", label, "PO:", poVal, "Expected:", expVal, "Billed:", bilVal);
                }
            });
        }

        debugLog("Grand Total (before rounding):", grandTotal);
        debugLog("Expected Grand Total (before rounding):", expectedGrandTotal);
        debugLog("Billed Grand Total (before rounding):", billedGrandTotal);
        debugLog("To Invoice Total:", toInvoiceTotal);

        // ── Round to 2 decimal places ──
        const roundTo2 = (value) => {
            return Math.round((value + Number.EPSILON) * 100) / 100;
        };

        const roundedGrandTotal = roundTo2(grandTotal);
        const roundedExpectedGrandTotal = roundTo2(expectedGrandTotal);
        const roundedToInvoiceTotal = roundTo2(toInvoiceTotal);
        const roundedBilledGrandTotal = roundTo2(billedGrandTotal);

        debugLog("Rounded Grand Total:", roundedGrandTotal);
        debugLog("Rounded Expected:", roundedExpectedGrandTotal);
        debugLog("Rounded To Invoice:", roundedToInvoiceTotal);
        debugLog("Rounded Billed:", roundedBilledGrandTotal);

        // ================================================================
        // FIX: Check ALL values before updating
        // ================================================================
        const hasChanged = (
            _lastValues.grandTotal !== roundedGrandTotal ||
            _lastValues.expectedGrandTotal !== roundedExpectedGrandTotal ||
            _lastValues.toInvoiceGrandTotal !== roundedToInvoiceTotal ||
            _lastValues.billedGrandTotal !== roundedBilledGrandTotal
        );

        debugLog("Last values:", _lastValues);
        debugLog("Has changed:", hasChanged);

        if (!hasChanged) {
            debugLog("Values unchanged, skipping update");
            debugLog("=== calculateGrandTotal #" + _updateCounter + " END (skipped) ===");
            return;
        }

        // Store new values
        _lastValues.grandTotal = roundedGrandTotal;
        _lastValues.expectedGrandTotal = roundedExpectedGrandTotal;
        _lastValues.toInvoiceGrandTotal = roundedToInvoiceTotal;
        _lastValues.billedGrandTotal = roundedBilledGrandTotal;
        _lastUpdateTime = now;

        debugLog("Values changed, updating...");

        // ── Calculate percentages ──
        const percentage = revenueTotal > 0 ? (roundedGrandTotal / revenueTotal) * 100 : 0;
        const expectedPercentage = revenueTotal > 0 ? (roundedExpectedGrandTotal / revenueTotal) * 100 : 0;
        const toInvoicePercentage = revenueTotal > 0 ? (roundedToInvoiceTotal / revenueTotal) * 100 : 0;
        const billedPercentage = revenueTotal > 0 ? (roundedBilledGrandTotal / revenueTotal) * 100 : 0;

        debugLog("Percentages - Total:", percentage, "Expected:", expectedPercentage, "To Invoice:", toInvoicePercentage, "Billed:", billedPercentage);

        // ── Update Grand Total Section ──
        const grandTotalSection = subsections[2];
        const table = grandTotalSection.querySelector('.table');

        if (table) {
            const rows = table.querySelectorAll('tr');
            debugLog("Grand Total section rows:", rows.length);

            rows.forEach((row) => {
                const firstCell = row.querySelector('td:first-child, th:first-child');
                if (firstCell) {
                    const label = firstCell.textContent.trim();
                    debugLog("Row label:", label);

                    // Check for "Total" in English or Dutch
                    if (label === 'Total' || label === 'Totaal' || label === 'Totaal' || label.includes('Totaal')) {
                        const cells = row.querySelectorAll('td, th');
                        debugLog("Found Total/Totaal row, cells:", cells.length);

                        const formattedGrandTotal = formatCurrency(roundedGrandTotal, currencyId);
                        const formattedExpected = formatCurrency(roundedExpectedGrandTotal, currencyId);
                        const formattedToInvoice = formatCurrency(roundedToInvoiceTotal, currencyId);
                        const formattedBilled = formatCurrency(roundedBilledGrandTotal, currencyId);

                        const percentText = formatPercent(percentage, roundedGrandTotal);
                        const expectedPercentText = formatPercent(expectedPercentage, roundedExpectedGrandTotal);
                        const toInvoicePercentText = formatPercent(toInvoicePercentage, roundedToInvoiceTotal);
                        const billedPercentText = formatPercent(billedPercentage, roundedBilledGrandTotal);

                        debugLog("Formatted - Grand:", formattedGrandTotal, "Expected:", formattedExpected, "To Invoice:", formattedToInvoice, "Billed:", formattedBilled);

                        cells.forEach((cell, index) => {
                            // PO Margin column (index 1)
                            if (index === 1) {
                                const oldContent = cell.innerHTML;
                                cell.innerHTML = `${formattedGrandTotal}<br/><small>${percentText}</small>`;
                                cell.className = `text-end fw-bold ${roundedGrandTotal >= 0 ? 'text-success' : 'text-danger'}`;
                                cell.removeAttribute('style');
                                debugLog("Updated cell[1]:", oldContent, "->", cell.innerHTML);
                            }

                            // Expected column (index 2)
                            if (index === 2) {
                                const oldContent = cell.innerHTML;
                                cell.innerHTML = `${formattedExpected}<br/><small>${expectedPercentText}</small>`;
                                cell.className = `text-end fw-bold ${roundedExpectedGrandTotal >= 0 ? 'text-success' : 'text-danger'}`;
                                cell.removeAttribute('style');
                                debugLog("Updated cell[2]:", oldContent, "->", cell.innerHTML);
                            }

                            // To Invoice / To Bill column (index 3)
                            if (index === 3) {
                                const oldContent = cell.innerHTML;
                                cell.innerHTML = `${formattedToInvoice}<br/><small>${toInvoicePercentText}</small>`;
                                cell.className = `text-end fw-bold ${roundedToInvoiceTotal >= 0 ? 'text-success' : 'text-danger'}`;
                                cell.removeAttribute('style');
                                debugLog("Updated cell[3]:", oldContent, "->", cell.innerHTML);
                            }

                            // Invoiced/Billed column (index 4)
                            if (index === 4) {
                                const oldContent = cell.innerHTML;
                                cell.innerHTML = `${formattedBilled}<br/><small>${billedPercentText}</small>`;
                                cell.className = `text-end fw-bold ${roundedBilledGrandTotal >= 0 ? 'text-success' : 'text-danger'}`;
                                cell.removeAttribute('style');
                                debugLog("Updated cell[4]:", oldContent, "->", cell.innerHTML);
                            }
                        });
                    }
                }
            });
        }
    } catch (error) {
        debugLog("calculateGrandTotal error:", error);
    }
    debugLog("=== calculateGrandTotal #" + _updateCounter + " END ===");
}

// ── INITIALIZATION ──────────────────────────────────────────────

function init() {
    debugLog("=== INIT START ===");

    // Reset cache on new load
    _cachedCurrencyId = null;
    _cachedCurrencySymbol = null;
    _lastValues = {
        grandTotal: null,
        expectedGrandTotal: null,
        toInvoiceGrandTotal: null,
        billedGrandTotal: null
    };
    _updateCounter = 0;

    debugLog("Cache reset");

    setTimeout(addPOMarginColumn, 100);
    setTimeout(addCurrencyToAllColumns, 150);
    setTimeout(updatePOMarginFromData, 300);
    setTimeout(addCurrencyToAllColumns, 350);
    setTimeout(updatePOMarginFromData, 600);
    setTimeout(addCurrencyToAllColumns, 650);
    setTimeout(updatePOMarginFromData, 1000);
    setTimeout(addCurrencyToAllColumns, 1050);
    setTimeout(updatePOMarginFromData, 1500);
    setTimeout(addCurrencyToAllColumns, 1550);
    setTimeout(calculateGrandTotal, 800);
    setTimeout(calculateGrandTotal, 1200);

    debugLog("=== INIT END ===");
}

const observer = new MutationObserver(() => {
    debugLog("=== MutationObserver triggered ===");
    setTimeout(addPOMarginColumn, 200);
    setTimeout(addCurrencyToAllColumns, 250);
    setTimeout(updatePOMarginFromData, 300);
    setTimeout(addCurrencyToAllColumns, 350);
});

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
        debugLog("DOMContentLoaded");
        observer.observe(document.body, {
            childList: true,
            subtree: true,
        });
        init();
    });
} else {
    debugLog("Document already loaded");
    observer.observe(document.body, {
        childList: true,
        subtree: true,
    });
    init();
}

// Patch Odoo component
import { patch } from "@web/core/utils/patch";
import { ProjectRightSidePanel } from "@project/components/project_right_side_panel/project_right_side_panel";

try {
    debugLog("Patching ProjectRightSidePanel");
    patch(ProjectRightSidePanel.prototype, {
        setup() {
            debugLog("ProjectRightSidePanel.setup");
            super.setup();
            setTimeout(() => {
                this._updatePoMarginData();
            }, 200);
        },

        async loadData() {
            debugLog("ProjectRightSidePanel.loadData START");
            await super.loadData(...arguments);

            const stateData = this.state?.data;
            debugLog("stateData:", stateData ? "available" : "null");

            if (stateData) {
                const profKey = Object.keys(stateData).find(k => {
                    const v = stateData[k];
                    return v && typeof v === 'object' && (v.costs || v.revenues);
                });
                debugLog("profKey:", profKey);

                if (profKey) {
                    // Reset cache on new data
                    _cachedCurrencyId = null;
                    _cachedCurrencySymbol = null;
                    _lastValues = {
                        grandTotal: null,
                        expectedGrandTotal: null,
                        toInvoiceGrandTotal: null,
                        billedGrandTotal: null
                    };
                    debugLog("Cache reset on loadData");

                    window.__odoo_profitability_data = stateData[profKey];
                    debugLog("Set profitability data");

                    setTimeout(() => {
                        debugLog("loadData timeout - updating UI");
                        addPOMarginColumn();
                        addCurrencyToAllColumns();
                        updatePOMarginFromData();
                        setTimeout(addCurrencyToAllColumns, 100);
                    }, 100);
                }
            }
            debugLog("ProjectRightSidePanel.loadData END");
        },

        _updatePoMarginData() {
            debugLog("ProjectRightSidePanel._updatePoMarginData");
            const stateData = this.state?.data;
            if (stateData) {
                const profKey = Object.keys(stateData).find(k => {
                    const v = stateData[k];
                    return v && typeof v === 'object' && (v.costs || v.revenues);
                });
                if (profKey) {
                    // Reset cache on update
                    _cachedCurrencyId = null;
                    _cachedCurrencySymbol = null;
                    _lastValues = {
                        grandTotal: null,
                        expectedGrandTotal: null,
                        toInvoiceGrandTotal: null,
                        billedGrandTotal: null
                    };
                    debugLog("Cache reset on _updatePoMarginData");

                    window.__odoo_profitability_data = stateData[profKey];
                    addPOMarginColumn();
                    addCurrencyToAllColumns();
                    updatePOMarginFromData();
                    setTimeout(addCurrencyToAllColumns, 100);
                }
            }
        }
    });
} catch (error) {
    debugLog("Patch failed:", error);
}