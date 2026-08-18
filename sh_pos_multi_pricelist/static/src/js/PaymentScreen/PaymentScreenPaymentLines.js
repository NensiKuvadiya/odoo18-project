odoo.define("sh_pos_multi_pricelist.PaymentScreenPaymentLines", function (require) {
    "use strict";

    const Registries = require("point_of_sale.Registries");
    const PaymentScreenPaymentLines = require("point_of_sale.PaymentScreenPaymentLines");

    const SHPaymentScreenPaymentLines = (PaymentScreenPaymentLines) =>
    class extends PaymentScreenPaymentLines {
        formatLineAmount(paymentline) {
            if(this.env.pos.config.sh_enable_payment_in_pricelist && this.env.pos.get_order().get_is_pricelist_currency()){
                var currency_id = this.env.pos.get_order().pricelist.currency_id[0];
                var currency = this.env.pos.db.currency_by_id[currency_id];
                var from_currency_id = this.env.pos.config.currency_id[0];
                var from_currency = this.env.pos.db.currency_by_id[from_currency_id];
//                var amount = this.env.pos.convert_currency(from_currency, currency, paymentline.get_amount());
                var amount = paymentline.get_amount()
                return this.env.pos.format_currency_no_symbol(amount);
            }else{
                return super.formatLineAmount(paymentline)
            }
        }
    };
    Registries.Component.extend(PaymentScreenPaymentLines, SHPaymentScreenPaymentLines);

});
