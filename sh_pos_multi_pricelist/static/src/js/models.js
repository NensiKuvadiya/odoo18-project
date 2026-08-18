odoo.define("sh_pos_multi_pricelist.models", function (require) {
    "use strict";

    const { PosGlobalState, Order, Orderline, Payment ,Product } = require('point_of_sale.models');
    var DB = require("point_of_sale.DB");
    var utils = require("web.utils");
    var round_pr = utils.round_precision;
    var field_utils = require("web.field_utils");
    var round_di = utils.round_decimals;
    const Registries = require("point_of_sale.Registries");

    const shProduct = (Product) => class shProduct extends Product {
        get_price(pricelist, quantity, price_extra){
            var self = this;
            var date = moment();
    
            // In case of nested pricelists, it is necessary that all pricelists are made available in
            // the POS. Display a basic alert to the user in this case.
            if (!pricelist) {
                alert(_t(
                    'An error occurred when loading product prices. ' +
                    'Make sure all pricelists are available in the POS.'
                ));
            }
    
            var pricelist_items = _.filter(
                self.applicablePricelistItems[pricelist.id],
                function (item) {
                    return self.isPricelistItemUsable(item, date);
                }
            );
            
            var price = self.lst_price;
            if (price_extra){
                price += price_extra;
            }
            _.find(pricelist_items, function (rule) {
                if (rule.min_quantity && quantity < rule.min_quantity) {
                    return false;
                }
                
                if (rule.base === 'pricelist') {
                    var base_pricelist = _.find(self.pos.pricelists, function (pricelist) {
                        return pricelist.id === rule.base_pricelist_id[0];});
                    if (base_pricelist ) {
                        price = self.get_price(base_pricelist, quantity);
                        var currency_id = self.pos.config.currency_id[0];
                        var currency = self.pos.db.currency_by_id[currency_id];
                        
                        var from_currency_id = base_pricelist.currency_id[0];
                        var from_currency = self.pos.db.currency_by_id[from_currency_id];
//                        let converted_price = self.pos.convert_currency(from_currency, currency, price)
                        let converted_price = price
                        price = converted_price
                    }
                } else if (rule.base === 'standard_price') {
                    price = self.standard_price;
                } 
    
                if (rule.compute_price === 'fixed') {
                    price = rule.fixed_price;
                    var currency_id = self.pos.config.currency_id[0];
                    var currency = self.pos.db.currency_by_id[currency_id];
                    var from_currency_id = self.pos.get_order().pricelist.currency_id[0];
                    var from_currency = self.pos.db.currency_by_id[from_currency_id];
//                    let converted_price = self.pos.convert_currency(  from_currency, currency, price)
                    let converted_price = price
//                    price = converted_price
                    return true;
                } else if (rule.compute_price === 'percentage') {
                    price = price - (price * (rule.percent_price / 100));
                    return true;
                }
                 else if (rule.compute_price === 'free') {
                    price = rule.fixed_price;
//                    console.log('price...', price)
                    var currency_id = self.pos.config.currency_id[0];
//                    console.log('currency_id...', currency_id)
                    var currency = self.pos.db.currency_by_id[currency_id];
//                    console.log('currency...', currency)
                    var from_currency_id = self.pos.get_order().pricelist.currency_id[0];
//                    console.log('from_currency_id...', from_currency_id)
                    var from_currency = self.pos.db.currency_by_id[from_currency_id];
//                    console.log('from_currency...', from_currency)
//                    let converted_price = self.pos.convert_currency(  from_currency, currency, price)
                    let converted_price = price
                    price = converted_price
//                    self.pos.currency = from_currency;
//                    let order = self.pos.get_order()
//                    order.display_currency = from_currency
//                    order.trigger('change');
//                    self.pos.chrome?.render();
//                     self.pos.get_order().trigger('change');
//                     console.log('POS currency updated to:', self.pos.currency);
                    return true;
                }
                 else {
                    var price_limit = price;
                    price = price - (price * (rule.price_discount / 100));
                    if (rule.price_round) {
                        price = round_pr(price, rule.price_round);
                    }
                    if (rule.price_surcharge) {
                        price += rule.price_surcharge;
                    }
                    if (rule.price_min_margin) {
                        price = Math.max(price, price_limit + rule.price_min_margin);
                    }
                    if (rule.price_max_margin) {
                        price = Math.min(price, price_limit + rule.price_max_margin);
                    }
                    return true;
                }
                
                return false;
            });
    
            // This return value has to be rounded with round_di before
            // being used further. Note that this cannot happen here,
            // because it would cause inconsistencies with the backend for
            // pricelist that have base == 'pricelist'.
            
            return price;
        }

    }
    Registries.Model.extend(Product, shProduct);

    DB.include({
        init: function (options) {
            this._super(options);
            this.currencies = [];
            this.currency_by_id = {};
        },

        add_currencies: function (currencies) {
            if (!currencies instanceof Array) {
                currencies = [currencies];
            }
            for (var i = 0, len = currencies.length; i < len; i++) {
                var currency = currencies[i];
                this.currencies.push(currency);
                this.currency_by_id[currency.id] = currency;
            }
        },
    });

    const shPricelistGlobalState = (PosGlobalState) => class shPricelistGlobalState extends PosGlobalState {
        constructor(obj, options) {
            super(obj,options);
            this.pay_currency_amount = {}
        }
        async _processData(loadedData) {
            await super._processData(...arguments);
            var self = this
            self.currencies = loadedData['res.currency'] || [];
            
            if (!self.currencies instanceof Array) {
                self.currencies = [currencies];
            }
            for (var i = 0, len = self.currencies.length; i < len; i++) {
                var currency = self.currencies[i];
                if(currency.id == self.config.currency_id[0]){
                    self.currency = currency
                }
            }
            if (self.currency.rounding > 0 && self.currency.rounding < 1) {
                self.currency.decimals = Math.ceil(Math.log(1.0 / self.currency.rounding) / Math.log(10));
            } else {
                self.currency.decimals = 0;
            }

            self.company_currency = self.currencies[1];
            self.db.add_currencies(self.currencies);
            if(loadedData['amount_by_currency']){
                self.pay_currency_amount = loadedData['amount_by_currency']
            }
            
        }
        
        convert_currency (from_currency, currency, amount) { 
            var screenlist = []
            if(!this.get_order().get_is_pricelist_currency()){
                screenlist.push("PaymentScreen")
                screenlist.push("ReceiptScreen")
            }
            if (this.get_order().get_screen_data() && !screenlist.includes(this.get_order().get_screen_data().name)) {
                amount = parseFloat(amount) * (parseFloat(currency.rate) / parseFloat(from_currency.rate));
                return amount;
            } else {
                return amount;
            }
        }

        format_currency (amount, precision) {
            var currency_id = this.env.pos.get_order().pricelist.currency_id[0];
            var currency = this.env.pos.db.currency_by_id[currency_id];
            var from_currency_id = this.env.pos.config.currency_id[0];
            var from_currency = this.env.pos.db.currency_by_id[from_currency_id];

//                amount = this.convert_currency(from_currency, currency, amount);
                amount = this.format_currency_no_symbol(amount, precision);

            if (currency.position === "after") {
                var screenlist = ["ReceiptScreen"]
                if(!this.config.sh_enable_payment_in_pricelist || !this.get_order().get_is_pricelist_currency()){
                    screenlist.push("PaymentScreen")
                }
                if(this.get_order().get_is_pricelist_currency()){
                    return amount + " " + (currency.symbol || "");
                }else{
                    // return (from_currency.symbol || "") + " " + amount;
                    return amount + " " + (from_currency.symbol || "");
                }
            } else {
                var screenlist = ["ReceiptScreen"]
                if(!this.config.sh_enable_payment_in_pricelist || !this.get_order().get_is_pricelist_currency()){
                    screenlist.push("PaymentScreen")
                }
                if(this.get_order().get_is_pricelist_currency()){
                    return (currency.symbol || "") + " " + amount;    
                }else{
                    return (from_currency.symbol || "") + " " + amount;
                }
            }
        }
        format_currency_no_symbol (amount, precision) {
            var currency_id = this.env.pos.get_order().pricelist.currency_id[0];
            var currency = this.env.pos.db.currency_by_id[currency_id];
            var decimals = currency.decimals || 2;
            
            if (precision && this.env.pos.dp[precision] !== undefined) {
                decimals = this.env.pos.dp[precision];
            }
            
            if (typeof amount === "number") {
                amount = round_di(amount, decimals).toFixed(decimals);
                amount = field_utils.format.float(round_di(amount, decimals), { digits: [69, decimals] });
            }

            return amount;
        }
    }

    Registries.Model.extend(PosGlobalState, shPricelistGlobalState);

    const shPosOrderLine = (Orderline) => class shPosOrderLine extends Orderline {
        export_for_printing() {
            const lines = super.export_for_printing(...arguments);
            if(this.pos.get_order().get_is_pricelist_currency()){
                var currency_id = this.pos.get_order().pricelist.currency_id[0];
                var currency = this.pos.db.currency_by_id[currency_id];
                var from_currency_id = this.pos.config.currency_id[0];
                var from_currency = this.pos.db.currency_by_id[from_currency_id];
//                var amount = this.pos.convert_currency(from_currency, currency, this.get_unit_price())
                var amount = this.get_unit_price()
                lines['price_display_one'] = amount
                lines['price_display'] = this.get_quantity() * amount;
            }
           
            return lines;

        }
    }
    Registries.Model.extend(Orderline, shPosOrderLine);


    const shPosOrder = (Order) => class shPosOrder extends Order {
        constructor(obj, options) {
            super(obj,options);
            this.is_pricelist_currency_payment = this && this.pos && this.pos.config && this.pos.config.sh_enable_payment_in_pricelist ? true : false;
        }

        init_from_JSON(json) {
            super.init_from_JSON(json);
            // Handle the sh_currency_id field
            this.sh_currency_id = json.sh_currency_id || false;
            console.log('DEBUG: Order init_from_JSON - sh_currency_id set to:', this.sh_currency_id);
        }

        export_as_JSON(){
            var json = super.export_as_JSON()
            json.sh_currency_id = this.pos.config.sh_enable_payment_in_pricelist && this.get_is_pricelist_currency() ? this.pricelist.currency_id[0] : this.pos.config.currency_id[0]
            return json
        }
        export_for_printing() {
            const receipt = super.export_for_printing(...arguments);

            var self = this;
            var currency_id = this.pricelist.currency_id[0];
            var currency = this.pos.db.currency_by_id[currency_id];
            var from_currency_id = this.pos.config.currency_id[0];
            var from_currency = this.pos.db.currency_by_id[from_currency_id];

            if(currency_id != from_currency_id && receipt.tax_details && receipt.tax_details.length > 0){
                _.each(receipt.tax_details, function(each_tax){
//                    each_tax['amount'] = (self.pos.convert_currency(from_currency,currency,each_tax['amount'])).toFixed(2)
                    each_tax['amount'] = each_tax['amount'].toFixed(2)
                });
            }
            return receipt

            
        }
        set_is_pricelist_currency(is_pricelist_currency_payment){
            this.is_pricelist_currency_payment = is_pricelist_currency_payment
        }
        get_is_pricelist_currency(){
            return this.is_pricelist_currency_payment;
        }

        is_paid(){
            if(this.pos.config.sh_enable_payment_in_pricelist && this.pos.get_order().get_is_pricelist_currency()){
                var currency_id = this.pos.get_order().pricelist.currency_id[0];
                var currency = this.pos.db.currency_by_id[currency_id];
                var from_currency_id = this.pos.config.currency_id[0];
                var from_currency = this.pos.db.currency_by_id[from_currency_id];

                var total_with_tax_converted = this.pos.convert_currency(from_currency, currency, this.pos.get_order().get_total_with_tax())
                var total_paid_converted = this.pos.convert_currency(from_currency, currency, this.pos.get_order().get_total_paid())
                var due = total_with_tax_converted.toFixed(2) - total_paid_converted + this.pos.get_order().get_rounding_applied();
                due = this.pos.convert_currency(currency, from_currency, due)
                due = this.pos.convert_currency(from_currency, currency, due)
                return due.toFixed(2) <= 0 && this.check_paymentlines_rounding();
            }else{
                return super.is_paid()
            }
        }
    }

    Registries.Model.extend(Order, shPosOrder);
    
    const shPaymentline = (Payment) => class shPaymentline extends Payment {
        constructor(obj, options) {
            super(obj,options);
            this.is_payment_manually = false
        }
    }
    Registries.Model.extend(Payment, shPaymentline);

})
