odoo.define("sh_pos_multi_pricelist.PaymentScreenStatus", function (require) {
    "use strict";
    
    const Registries = require("point_of_sale.Registries");
    const PaymentScreenStatus = require("point_of_sale.PaymentScreenStatus");

    const SHPaymentScreenStatus = (PaymentScreenStatus) =>
        class extends PaymentScreenStatus {
            changeCheckbox(event){
                var self = this;
                if ($(event.currentTarget).prop("checked") == true) {
                    self.env.pos.get_order().set_is_pricelist_currency(true);
                } else {
                    self.env.pos.get_order().set_is_pricelist_currency(false);
                }
            }
            get remainingText() {
                if(this.env.pos.config.sh_enable_payment_in_pricelist && this.env.pos.get_order().get_is_pricelist_currency()){
                    var currency_id = this.env.pos.get_order().pricelist.currency_id[0];
                    var currency = this.env.pos.db.currency_by_id[currency_id];
                    var from_currency_id = this.env.pos.config.currency_id[0];
                    var from_currency = this.env.pos.db.currency_by_id[from_currency_id];

//                    var total_with_tax_converted = this.env.pos.convert_currency(from_currency, currency, this.env.pos.get_order().get_total_with_tax())
                    var total_with_tax_converted = this.env.pos.get_order().get_total_with_tax()
//                    var total_paid_converted = this.env.pos.convert_currency(from_currency, currency, this.env.pos.get_order().get_total_paid())
                    var total_paid_converted = this.env.pos.get_order().get_total_paid()
                    var due = total_with_tax_converted.toFixed(2) - total_paid_converted + this.env.pos.get_order().get_rounding_applied();
//                    due = this.env.pos.convert_currency(currency, from_currency, due)
                    return this.env.pos.format_currency(
                        due > 0 ? due : 0
                    );
                }else{
                    return super.remainingText
                }
            }
            get changeText() {
                if(this.env.pos.config.sh_enable_payment_in_pricelist && this.env.pos.get_order().get_is_pricelist_currency()){
                    var currency_id = this.env.pos.get_order().pricelist.currency_id[0];
                    var currency = this.env.pos.db.currency_by_id[currency_id];
                    var from_currency_id = this.env.pos.config.currency_id[0];
                    var from_currency = this.env.pos.db.currency_by_id[from_currency_id];

//                    var total_with_tax_converted = this.env.pos.convert_currency(from_currency, currency, this.env.pos.get_order().get_total_with_tax())
                    var total_with_tax_converted = this.env.pos.get_order().get_total_with_tax()
                    var total_paid_converted = this.env.pos.get_order().get_total_paid()
//                    total_paid_converted = this.env.pos.convert_currency(from_currency, currency, this.env.pos.get_order().get_total_paid())
                    
                    var change = total_paid_converted - total_with_tax_converted - this.env.pos.get_order().get_rounding_applied();
//                    var converted_change = this.env.pos.convert_currency(currency, from_currency, Math.max(0,change))
                    var converted_change = change

                    return this.env.pos.format_currency(converted_change);
                }else{
                    return super.changeText
                }
            }
        };
    Registries.Component.extend(PaymentScreenStatus, SHPaymentScreenStatus);
});
