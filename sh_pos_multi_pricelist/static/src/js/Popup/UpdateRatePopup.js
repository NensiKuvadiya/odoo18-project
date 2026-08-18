odoo.define('sh_pos_multi_pricelist.UpdateRatePopup', function(require) {
    'use strict';

    const AbstractAwaitablePopup = require('point_of_sale.AbstractAwaitablePopup');
    const Registries = require('point_of_sale.Registries');    
 
    class UpdateRatePopup extends AbstractAwaitablePopup {
        setup() {
            super.setup()
        }
        keyPressOnTextBox(e){
            var charCode = (e.which) ? e.which : e.keyCode    

            if (String.fromCharCode(charCode).match(/[^0-9.]/g)){
                e.preventDefault();
            }

        }
        confirm(){
            if($('.change_rate_textbox') && $('.change_rate_textbox').val()){
                this.env.pos.db.currency_by_id[this.env.pos.get_order().pricelist.currency_id[0]].rate = parseFloat($('.change_rate_textbox').val())
                super.confirm()
            }else{
                alert("Please enter rate.")
            }
        }
    }

    UpdateRatePopup.template ='UpdateRatePopup';
    Registries.Component.add(UpdateRatePopup);

    return UpdateRatePopup
});


