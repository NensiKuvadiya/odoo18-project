odoo.define("sh_pos_multi_pricelist.PaymentScreen", function (require) {
    "use strict";
    
    const Registries = require("point_of_sale.Registries");
    const PaymentScreen = require("point_of_sale.PaymentScreen");
    const NumberBuffer = require('point_of_sale.NumberBuffer');

    const SHPaymentScreen = (PaymentScreen) =>
        class extends PaymentScreen {
            _updateSelectedPaymentline() {
                
                if(this.selectedPaymentLine){
                    if (NumberBuffer.get() != null){
                        this.selectedPaymentLine.is_payment_manually = true
                    }
                }
                var res = super._updateSelectedPaymentline()
                if(this.selectedPaymentLine){
                    if (NumberBuffer.get() != null){
                        if(this.env.pos.config.sh_enable_payment_in_pricelist && this.env.pos.get_order().get_is_pricelist_currency()){
                            var currency_id = this.env.pos.get_order().pricelist.currency_id[0];
                            var currency = this.env.pos.db.currency_by_id[currency_id];
                            var from_currency_id = this.env.pos.config.currency_id[0];
                            var from_currency = this.env.pos.db.currency_by_id[from_currency_id];
                            var amount = NumberBuffer.getFloat()
//                            var amount = this.env.pos.convert_currency(currency, from_currency, NumberBuffer.getFloat());
                            this.selectedPaymentLine.set_amount(amount);
                        }
                    }
                }
                return res
            }
            deletePaymentLine(event) {
                var self = this;
                super.deletePaymentLine(event);
                if(self.env.pos.config.sh_enable_payment_in_pricelist && this.paymentLines.length == 0){
                    this.env.pos.get_order().set_is_pricelist_currency(true)
                }
            }
            updateRate(){
                this.showPopup("UpdateRatePopup")
            }
            async _finalizeValidation() {
                super._finalizeValidation()
                if(this.env.pos.config.sh_enable_payment_in_pricelist){
                    if(this.env.pos.get_order().get_is_pricelist_currency()){
                        var total = this.env.pos.get_order().get_total_with_tax()
    
                        var currency_id = this.env.pos.get_order().pricelist.currency_id[0];
                        var currency = this.env.pos.db.currency_by_id[currency_id];
                        var from_currency_id = this.env.pos.config.currency_id[0];
                        var from_currency = this.env.pos.db.currency_by_id[from_currency_id];
    
//                        total = this.env.pos.convert_currency(from_currency, currency, total);
                        if(this.env.pos.get_order().pricelist && this.env.pos.get_order().pricelist.currency_id){
                            if(this.env.pos.pay_currency_amount && this.env.pos.pay_currency_amount[this.env.pos.get_order().pricelist.currency_id[0]]){
                                this.env.pos.pay_currency_amount[this.env.pos.get_order().pricelist.currency_id[0]] = this.env.pos.pay_currency_amount[this.env.pos.get_order().pricelist.currency_id[0]] + parseFloat(total.toFixed(2))
                            }else{
                                this.env.pos.pay_currency_amount[this.env.pos.get_order().pricelist.currency_id[0]] = parseFloat(total.toFixed(2))
                            }
                        }
                    }else{
                        if(this.env.pos.config.currency_id){
                            if(this.env.pos.pay_currency_amount && this.env.pos.pay_currency_amount[this.env.pos.config.currency_id[0]]){
                                this.env.pos.pay_currency_amount[this.env.pos.config.currency_id[0]] = this.env.pos.pay_currency_amount[this.env.pos.config.currency_id[0]] + parseFloat(this.env.pos.get_order().get_total_with_tax().toFixed(2))
                            }else{
                                this.env.pos.pay_currency_amount[this.env.pos.config.currency_id[0]] = parseFloat(this.env.pos.get_order().get_total_with_tax().toFixed(2))
                            }
                        }
                    }

                }
            }
        };
    Registries.Component.extend(PaymentScreen, SHPaymentScreen);
});
