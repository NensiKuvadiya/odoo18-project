/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

class FreightDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        
        this.state = useState({
            air_warehouse: 0,
            air_shipped: 0,
            ocean_warehouse: 0,
            ocean_shipped: 0,
            on_hold: 0,
            manifests: 0,
            all_packages: 0,
        });

        onWillStart(async () => {
            await this.loadDashboardData();
        });
    }

    async loadDashboardData() {
        // Air Warehouse
        const air_warehouse = await this.orm.searchCount("freight.package", [
            ["carrier_type", "=", "air"],
            ["shipping_status", "=", "in_warehouse"]
        ]);
        
        // Air Shipped
        const air_shipped = await this.orm.searchCount("freight.package", [
            ["carrier_type", "=", "air"],
            ["shipping_status", "=", "shipped"]
        ]);
        
        // Ocean Warehouse
        const ocean_warehouse = await this.orm.searchCount("freight.package", [
            ["carrier_type", "=", "ocean"],
            ["shipping_status", "=", "in_warehouse"]
        ]);
        
        // Ocean Shipped
        const ocean_shipped = await this.orm.searchCount("freight.package", [
            ["carrier_type", "=", "ocean"],
            ["shipping_status", "=", "shipped"]
        ]);
        
        // On Hold
        const on_hold = await this.orm.searchCount("freight.package", [
            ["shipping_status", "=", "on_hold"]
        ]);
        
        // Manifests
        const manifests = await this.orm.searchCount("freight.shipment", []);
        
        // All Packages
        const all_packages = await this.orm.searchCount("freight.package", []);
        
        this.state.air_warehouse = air_warehouse;
        this.state.air_shipped = air_shipped;
        this.state.ocean_warehouse = ocean_warehouse;
        this.state.ocean_shipped = ocean_shipped;
        this.state.on_hold = on_hold;
        this.state.manifests = manifests;
        this.state.all_packages = all_packages;
    }

    onCardClick(ev) {
        const action_type = ev.currentTarget.dataset.action;
        let action_name, domain, context;

        switch(action_type) {
            case 'air_warehouse':
                action_name = 'dss_freight_management.action_air_freight_package_warehouse';
                break;
            case 'air_shipped':
                action_name = 'dss_freight_management.action_air_freight_package_shipped';
                break;
            case 'ocean_warehouse':
                action_name = 'dss_freight_management.action_ocean_freight_package_warehouse';
                break;
            case 'ocean_shipped':
                action_name = 'dss_freight_management.action_ocean_freight_package_shipped';
                break;
            case 'on_hold':
                action_name = 'dss_freight_management.action_freight_package_on_hold';
                break;
            case 'manifests':
                action_name = 'dss_freight_management.action_freight_shipment';
                break;
            case 'all_packages':
                action_name = 'dss_freight_management.action_freight_package';
                break;
        }

        if (action_name) {
            this.action.doAction(action_name);
        }
    }
}

FreightDashboard.template = "dss_freight_management.freight_dashboard_template";

registry.category("actions").add("freight_dashboard", FreightDashboard);
