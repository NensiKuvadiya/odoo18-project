/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class FreightDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            data: {
                air_warehouse: 0,
                air_shipped: 0,
                ocean_warehouse: 0,
                ocean_shipped: 0,
                on_hold: 0,
                manifests: 0,
                total_packages: 0,
            }
        });

        onWillStart(async () => {
            await this.loadDashboardData();
        });
    }

    async loadDashboardData() {
        const data = await this.orm.call(
            "freight.dashboard",
            "get_dashboard_data",
            []
        );
        this.state.data = data;
    }

    onCardClick(action) {
        const actionMap = {
            'air_warehouse': 'shipping_system.action_air_freight_warehouse',
            'air_shipped': 'shipping_system.action_air_freight_shipped',
            'ocean_warehouse': 'shipping_system.action_ocean_freight_warehouse',
            'ocean_shipped': 'shipping_system.action_ocean_freight_shipped',
            'on_hold': 'shipping_system.action_on_hold_packages',
            'manifests': 'shipping_system.action_shipment_manifests',
            'all_packages': 'shipping_system.action_all_packages',
        };

        if (actionMap[action]) {
            this.action.doAction(actionMap[action]);
        }
    }
}

FreightDashboard.template = "shipping_system.Dashboard";

registry.category("actions").add("shipping_system.dashboard", FreightDashboard);