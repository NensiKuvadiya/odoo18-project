odoo.define("sh_pos_multi_pricelist.ProductScreen", function (require) {
    "use strict";
    
    const Registries = require("point_of_sale.Registries");
    const ProductScreen = require("point_of_sale.ProductScreen");

    const SHProductScreen = (ProductScreen) =>
        class extends ProductScreen {
            async _onClickPay() {
                super._onClickPay();
                // if(this.env.pos.config && this.env.pos.config.sh_enable_payment_in_pricelist){
                    this.env.pos.get_order().set_is_pricelist_currency(true)
                // }
            }
        };
    Registries.Component.extend(ProductScreen, SHProductScreen);
});
