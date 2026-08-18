/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { CalendarController } from "@web/views/calendar/calendar_controller";

patch(CalendarController.prototype, {
    createRecord(record) {

        if (record && record.start) {
            const clickedDate = record.start.toFormat("yyyy-MM-dd");

            // Store clicked date in localStorage or in the record
            // This will be available in the form
            this.props.context = {
                ...this.props.context,
                default_date_from: clickedDate + " 18:00:00",
                default_date_to: (record.start.plus({ days: 1 })).toFormat("yyyy-MM-dd") + " 16:00:00",
                default_booking_type: 'house',
                calendar_clicked_date: clickedDate,  // Store for reference
            };

        }

        const result = super.createRecord(...arguments);
        return result;
    },
});