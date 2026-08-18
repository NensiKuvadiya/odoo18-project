/** @odoo-module **/

import { SaleOrderLineProductField } from "@sale/js/sale_product_field";
import { patch } from "@web/core/utils/patch";

patch(SaleOrderLineProductField.prototype, {

    setup() {
        super.setup();
    },

    get label() {
        return "";
    },

    get productName() {
        const name = super.productName;
        return name;
    }
});

