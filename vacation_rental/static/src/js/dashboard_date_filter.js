/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { useService } from "@web/core/utils/hooks";
import { onMounted, onPatched, useState } from "@odoo/owl";

patch(KanbanController.prototype, {
    setup() {
        super.setup(...arguments);

        if (this.model?.config?.resModel !== "vacation.house") return;

        this.orm = useService("orm");
        this.vrDate = useState({ dateFrom: "", dateTo: "" });

        const savedFrom = localStorage.getItem("vr_dashboard_date_from");
        const savedTo   = localStorage.getItem("vr_dashboard_date_to");

        if (savedFrom) this.vrDate.dateFrom = savedFrom;
        if (savedTo)   this.vrDate.dateTo   = savedTo;

        onMounted(async () => {
            this._renderDateBar();
            if (this.vrDate.dateFrom || this.vrDate.dateTo) {
                await this._vrApply(this.vrDate.dateFrom, this.vrDate.dateTo, true);
            }
        });

        onPatched(() => {
            if (!document.getElementById("vr_date_bar")) {
                this._renderDateBar();
            }
            this._showAllKanbanCards();
        });
    },

    // -------------------------------------------------------------------------
    // Render date range bar (From → To)
    // -------------------------------------------------------------------------
    _renderDateBar() {
        if (this.model?.config?.resModel !== "vacation.house") return;
        if (document.getElementById("vr_date_bar")) return;

        const bar = document.createElement("div");
        bar.id = "vr_date_bar";
        bar.style.cssText = `
            padding: 8px 12px;
            background: #f8f9fa;
            border-bottom: 1px solid #dee2e6;
        `;

        bar.innerHTML = `
            <div style="display:flex; align-items:center; flex-wrap:wrap; gap:10px;">

                <span style="font-weight:600; font-size:13px; color:#495057; white-space:nowrap;">
                    📅 Booking Period:
                </span>

                <div style="display:flex; align-items:center; gap:6px;">
                    <label style="font-size:12px; color:#6c757d; margin:0;">From</label>
                    <input
                        type="date"
                        id="vr_date_from"
                        class="form-control form-control-sm"
                        style="width:150px;"
                        value="${this.vrDate.dateFrom}"
                        title="Start date"
                    />
                </div>

                <div style="display:flex; align-items:center; gap:6px;">
                    <label style="font-size:12px; color:#6c757d; margin:0;">To</label>
                    <input
                        type="date"
                        id="vr_date_to"
                        class="form-control form-control-sm"
                        style="width:150px;"
                        value="${this.vrDate.dateTo}"
                        title="End date"
                    />
                </div>

                <button
                    id="vr_btn_apply"
                    class="btn btn-sm btn-primary"
                    title="Apply date range filter"
                    style="white-space:nowrap;"
                >
                    <i class="fa fa-search"></i> Search
                </button>

                <button
                    id="vr_btn_reset"
                    class="btn btn-sm btn-secondary"
                    title="Clear filter"
                    style="white-space:nowrap;"
                >
                    <i class="fa fa-times"></i> Clear
                </button>

                <!-- Active filter badge (shown when filter is applied) -->
                <span
                    id="vr_active_badge"
                    class="badge badge-info"
                    style="display:none; font-size:12px; padding:4px 8px;"
                ></span>

            </div>
        `;

        const cpTop = document.querySelector(".o_control_panel .o_cp_top");
        if (cpTop) cpTop.appendChild(bar);
        else document.querySelector(".o_control_panel")?.prepend(bar);

        // Events
        document.getElementById("vr_btn_apply").onclick = () => {
            const from = document.getElementById("vr_date_from").value;
            const to   = document.getElementById("vr_date_to").value;
            this._vrApply(from, to);
        };

        document.getElementById("vr_btn_reset").onclick = () => {
            this._vrReset();
        };

        // Allow pressing Enter on either date input to trigger search
        ["vr_date_from", "vr_date_to"].forEach(id => {
            const el = document.getElementById(id);
            if (el) {
                el.addEventListener("keydown", (e) => {
                    if (e.key === "Enter") {
                        document.getElementById("vr_btn_apply").click();
                    }
                });
                el.addEventListener("change", (e) => {
                    if (id === "vr_date_from") this.vrDate.dateFrom = e.target.value;
                    else this.vrDate.dateTo = e.target.value;
                });
            }
        });
    },

    // -------------------------------------------------------------------------
    // Apply date range — context ma store karo, model reload karo
    // -------------------------------------------------------------------------
    async _vrApply(dateFrom, dateTo, silent = false) {
        // Validation: from date must be <= to date
        if (dateFrom && dateTo && dateFrom > dateTo) {
            alert("⚠️ Start date cannot be after end date!");
            return;
        }

        this.vrDate.dateFrom = dateFrom || "";
        this.vrDate.dateTo   = dateTo   || "";

        // LocalStorage ma save karo
        if (dateFrom) localStorage.setItem("vr_dashboard_date_from", dateFrom);
        else          localStorage.removeItem("vr_dashboard_date_from");

        if (dateTo) localStorage.setItem("vr_dashboard_date_to", dateTo);
        else        localStorage.removeItem("vr_dashboard_date_to");

        // Context update
        this.model.config.context = Object.assign({}, this.model.config.context, {
            dashboard_date_from: dateFrom || false,
            dashboard_date_to:   dateTo   || false,
        });

        // Domain clean (no property ID filters)
        const baseDomain = (this.model?.config?.domain || []).filter(d =>
            !Array.isArray(d) || (
                d[0] !== "id" &&
                d[0] !== "house_id" &&
                d[0] !== "camping_id" &&
                d[0] !== "walk_in_id"
            )
        );
        this.model.config.domain = baseDomain;

        await this.model.load();
        this._showAllKanbanCards();
        this._updateActiveBadge(dateFrom, dateTo);
    },

    // -------------------------------------------------------------------------
    // Reset — clear everything
    // -------------------------------------------------------------------------
    async _vrReset() {
        const fromEl = document.getElementById("vr_date_from");
        const toEl   = document.getElementById("vr_date_to");
        if (fromEl) fromEl.value = "";
        if (toEl)   toEl.value   = "";

        this.vrDate.dateFrom = "";
        this.vrDate.dateTo   = "";

        localStorage.removeItem("vr_dashboard_date_from");
        localStorage.removeItem("vr_dashboard_date_to");

        const ctx = Object.assign({}, this.model.config.context);
        delete ctx.dashboard_date_from;
        delete ctx.dashboard_date_to;
        this.model.config.context = ctx;

        this.model.config.domain = (this.model.config.domain || []).filter(d =>
            !Array.isArray(d) || (
                d[0] !== "id" &&
                d[0] !== "house_id" &&
                d[0] !== "camping_id" &&
                d[0] !== "walk_in_id"
            )
        );

        await this.model.load();
        this._showAllKanbanCards();
        this._updateActiveBadge("", "");
    },

    // -------------------------------------------------------------------------
    // Show all cards (no JS-level hiding)
    // -------------------------------------------------------------------------
    _showAllKanbanCards() {
        document.querySelectorAll(".o_kanban_record").forEach(card => {
            card.style.display = "";
        });
    },

    // -------------------------------------------------------------------------
    // Active filter badge — "01/06 → 06/06" dikhavo
    // -------------------------------------------------------------------------
    _updateActiveBadge(dateFrom, dateTo) {
        const badge = document.getElementById("vr_active_badge");
        if (!badge) return;

        if (dateFrom || dateTo) {
            const fmt = (d) => {
                if (!d) return "—";
                const [y, m, day] = d.split("-");
                return `${day}/${m}/${y}`;
            };
            badge.style.display = "inline-block";
            badge.textContent = `🗓 ${fmt(dateFrom)} → ${fmt(dateTo)}`;
        } else {
            badge.style.display = "none";
            badge.textContent = "";
        }
    },
    // Kanban card "View Details" button click intercept
_onButtonClicked(params) {
    // Sirf vacation.house model ma intercept karo
    if (this.model?.config?.resModel === "vacation.house") {
        if (params.name === "action_view_current_reservation") {
            // Current date range context ma inject karo
            const extraContext = {
                dashboard_date_from: this.vrDate?.dateFrom || false,
                dashboard_date_to:   this.vrDate?.dateTo   || false,
            };
            params.context = Object.assign({}, params.context || {}, extraContext);
        }
    }
    return super._onButtonClicked(params);
},
});