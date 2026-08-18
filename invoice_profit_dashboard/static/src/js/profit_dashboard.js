/** @odoo-module **/

import { FormController } from "@web/views/form/form_controller";
import { patch } from "@web/core/utils/patch";
import { onMounted, onPatched } from "@odoo/owl";

// Helper functions
function fmt(val, decimals = 2) {
    if (val === undefined || val === null || isNaN(val)) return '—';
    return Number(val).toLocaleString('en-IN', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
    });
}

// Get currency symbol from invoice data (passed from backend)
function getCurrencySymbol(data) {
    // Currency symbol comes directly from the invoice's currency
    if (data && data.currency_symbol) {
        return data.currency_symbol;
    }
    // Fallback only if no currency data is available (should not happen in normal use)
    console.warn('Currency symbol not found in invoice data, using default');
    return '$';
}

function fmtCur(val, currencySymbol = '$', isNegative = false) {
    if (val === undefined || val === null || isNaN(val)) return '—';
    const absVal = Math.abs(val);
    const formatted = currencySymbol + ' ' + fmt(absVal, 2);
    // For negative values, put minus sign BEFORE currency symbol
    if (isNegative || val < 0) {
        return '- ' + formatted;
    }
    return formatted;
}

// Render functions
function renderDashboard(element, data) {
    if (!data || !data.lines || !data.lines.length) {
        element.innerHTML = '<div style="padding: 20px; text-align: center;">No data available</div>';
        return;
    }

    // Get currency symbol from invoice data (not hardcoded)
    const currencySymbol = getCurrencySymbol(data);
    const lines = data.lines;

    // Check if invoice is fully reversed (all quantities are zero or negative net)
    const isFullyReversed = lines.every(line => line.quantity <= 0);

    // For fully reversed invoices, force total profit to 0
    let totalSale = lines.reduce((s, l) => s + l.total_sale_amount, 0);
    let totalCost = lines.reduce((s, l) => s + l.total_cost_amount, 0);
    let totalProfit = lines.reduce((s, l) => s + l.total_profit, 0);

    if (isFullyReversed) {
        totalProfit = 0;
    }

    const totalReturnedAmount = lines.reduce((s, l) => s + ((l.returned_qty || 0) * l.sale_price), 0);
    const totalQuantity = lines.reduce((s, l) => s + Math.abs(l.quantity), 0);
    const avgMargin = totalSale && !isFullyReversed ? (totalProfit / totalSale) * 100 : 0;
    const avgProfitPerUnit = totalQuantity && !isFullyReversed ? totalProfit / totalQuantity : 0;

    let html = `
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; padding-bottom: 12px; border-bottom: 2px solid #875A7B;">
            <h2 style="margin: 0; font-size: 20px; color: #875A7B;">
                <i class="fa fa-bar-chart" style="margin-right: 8px;"></i>
                Profit Dashboard — ${data.invoice_number}
            </h2>
            <div style="background: #fff3cd; border: 1px solid #ffc107; border-radius: 20px; padding: 4px 14px; font-size: 12px; color: #856404;">
                Internal Use Only
            </div>
        </div>

        <div style="margin-bottom: 20px; padding: 15px; background: #f8f9fa; border-radius: 8px;">
            <div style="display: flex; gap: 20px; flex-wrap: wrap;">
                <span style="background: #f3e5f5; padding: 6px 15px; border-radius: 20px; font-size: 13px;">📄 Invoice: ${data.invoice_number}</span>
                <span style="background: white; padding: 6px 15px; border-radius: 20px; font-size: 13px;">👤 Customer: ${data.customer_name}</span>
                ${data.invoice_date ? `<span style="background: white; padding: 6px 15px; border-radius: 20px; font-size: 13px;">📅 Date: ${data.invoice_date}</span>` : ''}
            </div>
        </div>

        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 24px;">
            <div style="background: #f8f9fa; border-radius: 10px; padding: 14px; text-align: center; border-top: 3px solid #875A7B;">
                <div style="font-size: 11px; color: #6c757d; text-transform: uppercase;">Total Products</div>
                <div style="font-size: 22px; font-weight: bold;">${lines.length}</div>
            </div>
            <div style="background: #f8f9fa; border-radius: 10px; padding: 14px; text-align: center; border-top: 3px solid #28a745;">
                <div style="font-size: 11px; color: #6c757d; text-transform: uppercase;">Total Sale Amount</div>
                <div style="font-size: 22px; font-weight: bold; color: #28a745;">${fmtCur(totalSale, currencySymbol)}</div>
            </div>
            <div style="background: #f8f9fa; border-radius: 10px; padding: 14px; text-align: center; border-top: 3px solid #dc3545;">
                <div style="font-size: 11px; color: #6c757d; text-transform: uppercase;">Total Cost</div>
                <div style="font-size: 22px; font-weight: bold; color: #dc3545;">${fmtCur(totalCost, currencySymbol)}</div>
            </div>
            <div style="background: #f8f9fa; border-radius: 10px; padding: 14px; text-align: center; border-top: 3px solid #ffc107;">
                <div style="font-size: 11px; color: #6c757d; text-transform: uppercase;">Returns Value</div>
                <div style="font-size: 22px; font-weight: bold; color: #856404;">${fmtCur(totalReturnedAmount, currencySymbol)}</div>
            </div>
            <div style="background: #f8f9fa; border-radius: 10px; padding: 14px; text-align: center; border-top: 3px solid #28a745;">
                <div style="font-size: 11px; color: #6c757d; text-transform: uppercase;">Net Profit</div>
                <div style="font-size: 22px; font-weight: bold; color: ${totalProfit >= 0 ? '#28a745' : '#dc3545'};">${fmtCur(totalProfit, currencySymbol, totalProfit < 0)}</div>
            </div>
            <div style="background: #f8f9fa; border-radius: 10px; padding: 14px; text-align: center; border-top: 3px solid #875A7B;">
                <div style="font-size: 11px; color: #6c757d; text-transform: uppercase;">Avg Margin %</div>
                <div style="font-size: 22px; font-weight: bold;">${isFullyReversed ? '0.0' : fmt(avgMargin, 1)}%</div>
            </div>
        </div>

        <div style="overflow-x: auto; max-height: 450px; overflow-y: auto; border: 1px solid #dee2e6; border-radius: 8px;">
            <table style="width: 100%; border-collapse: collapse; font-size: 13px;">
                <thead>
                    <tr style="background: #875A7B; color: white; position: sticky; top: 0;">
                        <th style="padding: 12px; text-align: left;">Product</th>
                        <th style="padding: 12px; text-align: right;">Net Qty</th>
                        <th style="padding: 12px; text-align: right;">Sale Price</th>
                        <th style="padding: 12px; text-align: right;">Cost Price</th>
                        <th style="padding: 12px; text-align: right;">Profit/Unit</th>
                        <th style="padding: 12px; text-align: right;">Total Sale</th>
                        <th style="padding: 12px; text-align: right;">Total Cost</th>
                        <th style="padding: 12px; text-align: right;">Total Profit</th>
                        <th style="padding: 12px; text-align: right;">Margin %</th>
                    </tr>
                </thead>
                <tbody>
    `;

    lines.forEach((l, i) => {
        // For fully reversed lines, force values to 0
        const isLineReversed = l.quantity <= 0;
        const displayQuantity = Math.abs(l.quantity);
        const displayProfit = isFullyReversed ? 0 : (l.total_profit || 0);
        const displayTotalSale = isFullyReversed ? 0 : (l.total_sale_amount || 0);
        const displayTotalCost = isFullyReversed ? 0 : (l.total_cost_amount || 0);
        const profitPerUnit = (isFullyReversed || displayQuantity === 0) ? 0 : (displayProfit / displayQuantity);

        const returnInfo = (l.returned_qty && l.returned_qty > 0 && !isFullyReversed)
            ? `<div style="font-size: 10px; color: #dc3545; margin-top: 4px;">↩ ${fmt(l.returned_qty, 0)} returned</div>`
            : '';

        const marginPct = isFullyReversed ? 0 : l.margin_pct;
        let marginCls = marginPct >= 30 ? 'high' : marginPct >= 15 ? 'medium' : marginPct > 0 ? 'low' : 'zero';
        const marginBg = marginCls === 'high' ? '#d4edda' : marginCls === 'medium' ? '#fff3cd' : marginCls === 'low' ? '#fde8e8' : '#e9ecef';
        const marginColor = marginCls === 'high' ? '#155724' : marginCls === 'medium' ? '#856404' : marginCls === 'low' ? '#842029' : '#6c757d';

        html += `
            <tr style="border-bottom: 1px solid #f0f0f0;">
                <td style="padding: 10px 12px; text-align: left;">
                    <strong>${i + 1}. ${l.product_name}</strong>
                    ${returnInfo}
                    <div style="font-size: 10px; color: #888; margin-top: 4px;">${l.uom}</div>
                </td>
                <td style="padding: 10px 12px; text-align: right;"><strong>${fmt(displayQuantity, 2)}</strong></td>
                <td style="padding: 10px 12px; text-align: right;">${fmtCur(l.sale_price, currencySymbol)}</td>
                <td style="padding: 10px 12px; text-align: right;">${fmtCur(l.cost_price, currencySymbol)}</td>
                <td style="padding: 10px 12px; text-align: right; color: ${profitPerUnit >= 0 ? '#28a745' : '#dc3545'}; font-weight: 600;">${fmtCur(profitPerUnit, currencySymbol, profitPerUnit < 0)}</td>
                <td style="padding: 10px 12px; text-align: right;">${fmtCur(displayTotalSale, currencySymbol)}</td>
                <td style="padding: 10px 12px; text-align: right;">${fmtCur(displayTotalCost, currencySymbol)}</td>
                <td style="padding: 10px 12px; text-align: right; color: ${displayProfit >= 0 ? '#28a745' : '#dc3545'}; font-weight: 600;">${fmtCur(displayProfit, currencySymbol, displayProfit < 0)}</td>
                <td style="padding: 10px 12px; text-align: right;">
                    <span style="display: inline-block; padding: 2px 8px; border-radius: 12px; font-weight: 700; font-size: 11px; background: ${marginBg}; color: ${marginColor};">${isFullyReversed ? '0.0' : fmt(marginPct, 1)}%</span>
                </td>
            </tr>
        `;
    });

    const totalMargin = (totalSale && !isFullyReversed) ? (totalProfit / totalSale) * 100 : 0;
    let totalMarginCls = totalMargin >= 30 ? 'high' : totalMargin >= 15 ? 'medium' : totalMargin > 0 ? 'low' : 'zero';
    const totalMarginBg = totalMarginCls === 'high' ? '#d4edda' : totalMarginCls === 'medium' ? '#fff3cd' : totalMarginCls === 'low' ? '#fde8e8' : '#e9ecef';
    const totalMarginColor = totalMarginCls === 'high' ? '#155724' : totalMarginCls === 'medium' ? '#856404' : totalMarginCls === 'low' ? '#842029' : '#6c757d';

    html += `
                </tbody>
                <tfoot>
                    <tr style="background: #2d2d2d; color: white;">
                        <td colspan="4" style="padding: 12px;"><strong>TOTAL (${lines.length} item${lines.length !== 1 ? 's' : ''})</strong></td>
                        <td style="padding: 12px; text-align: right;"><strong>${fmtCur(avgProfitPerUnit, currencySymbol, avgProfitPerUnit < 0)}</strong></td>
                        <td style="padding: 12px; text-align: right;"><strong>${fmtCur(totalSale, currencySymbol)}</strong></td>
                        <td style="padding: 12px; text-align: right;"><strong>${fmtCur(totalCost, currencySymbol)}</strong></td>
                        <td style="padding: 12px; text-align: right;"><strong style="color: ${totalProfit >= 0 ? '#90ee90' : '#ff8888'}">${fmtCur(totalProfit, currencySymbol, totalProfit < 0)}</strong></td>
                        <td style="padding: 12px; text-align: right;">
                            <strong><span style="display: inline-block; padding: 2px 8px; border-radius: 12px; font-weight: 700; font-size: 12px; background: ${totalMarginBg}; color: ${totalMarginColor};">${isFullyReversed ? '0.0' : fmt(totalMargin, 1)}%</span></strong>
                        </td>
                    </tr>
                </tfoot>
            </table>
        </div>
        <div style="margin-top: 16px; text-align: center; font-size: 11px; color: #6c757d; padding: 10px; background: #f8f9fa; border-radius: 6px;">
            🔒 Internal use only — Cost prices and margins are confidential.<br/>
            Returns from linked credit notes are automatically deducted.
            ${isFullyReversed ? '<br/>⚠️ This invoice has been fully reversed. Net profit shown as 0.00.' : ''}
        </div>
    `;

    element.innerHTML = html;
}

// ─── Main patch ───────────────────────────────────────────────────────────────
patch(FormController.prototype, {
    setup() {
        super.setup();

        // Use OWL lifecycle hooks — these are called at the right time
        onMounted(() => {
            this._tryRenderProfitDashboard();
        });

        onPatched(() => {
            this._tryRenderProfitDashboard();
        });
    },

    /**
     * Read lines_data from the model and render dashboard.
     * Only runs when the wizard form is open (detects container element).
     */
    _tryRenderProfitDashboard() {
        try {
            const el = this.__owl__.bdom?.el || this.el;
            if (!el) return;

            // Only act on the wizard form — check for our specific container
            const container = el.querySelector('#profit_dashboard_render_target');
            if (!container) return;

            // Read data from model
            const rootData = this.model?.root?.data;
            if (!rootData) return;

            const rawData = rootData.lines_data;

            // rawData not ready yet — keep spinner, will re-run on next patch
            if (!rawData || rawData === 'false' || rawData === '' || rawData === '[]') {
                return;
            }

            // Avoid re-rendering if already done (check for table presence)
            if (container.querySelector('table')) return;

            // Parse and render
            let dashboardData;
            if (typeof rawData === 'string') {
                dashboardData = JSON.parse(rawData);
            } else {
                dashboardData = rawData;
            }

            if (dashboardData && dashboardData.lines) {
                renderDashboard(container, dashboardData);
            } else {
                container.innerHTML = '<div style="padding: 20px; text-align: center;">No products found on this invoice.</div>';
            }

        } catch (error) {
            console.error('Profit Dashboard render error:', error);
        }
    },
});