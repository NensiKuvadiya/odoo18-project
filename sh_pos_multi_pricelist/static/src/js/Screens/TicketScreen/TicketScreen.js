odoo.define('sh_pos_multi_pricelist.Screens.TicketScreen.TicketScreen', function (require) {
    'use strict';

    const TicketScreen = require('point_of_sale.TicketScreen');
    const Registries = require('point_of_sale.Registries');

    const ShPosMultiPricelistTicketScreen = (TicketScreen) =>
        class extends TicketScreen {
            getTotal(order) {                console.log('DEBUG: getTotal - order.sh_currency_id:', order.sh_currency_id);
                console.log('DEBUG: getTotal - default currency:', this.env.pos.config.currency_id[0]);
                
                // Check if order has sh_currency_id and it's different from the default currency
                if (order.sh_currency_id && order.sh_currency_id !== this.env.pos.config.currency_id[0]) {
                    console.log('Custom currency detected:', order.sh_currency_id);
                    // Get the currency object
                    const currency = this.env.pos.db.currency_by_id[order.sh_currency_id];
                    console.log('Currency object:', currency);
                    if (currency) {
                        // Format the total with the specific currency symbol
                        const amount = this.env.pos.format_currency_no_symbol(order.get_total_with_tax());
                        console.log('Formatted amount:', amount);
                        if (currency.position === 'after') {
                            return amount + ' ' + (currency.symbol || '');
                        } else {
                            return (currency.symbol || '') + ' ' + amount;
                        }
                    }
                }
                console.log('Using default currency formatting');
                // Fallback to original behavior
                return super.getTotal(order);
            }
        };

    Registries.Component.extend(TicketScreen, ShPosMultiPricelistTicketScreen);

    return ShPosMultiPricelistTicketScreen;
});
