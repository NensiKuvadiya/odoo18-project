/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";

// ── Sort priority: house=1, camping=2, walk_in=3 ──
const BOOKING_SORT_ORDER = {
    'house': 1,
    'camping': 2,
    'walk_in': 3,
};

patch(CalendarCommonRenderer.prototype, {

    // ── Override mapRecordsToEvents: filter cancelled + sort by booking_type ──
    mapRecordsToEvents() {
        // model.records is a plain object: { id: record, ... }
        const allRecords = this.props.model.records;

        // Step 1: Convert to array
        const recordsArray = Object.values(allRecords);

        // Step 2: Filter out cancelled reservations
        const filteredRecords = recordsArray.filter((rec) => {
            const state = rec.rawRecord?.state || '';
            return state !== 'cancelled';
        });

        // Step 3: Sort by booking_type priority
        filteredRecords.sort((a, b) => {
            const aType  = a.rawRecord?.booking_type || '';
            const bType  = b.rawRecord?.booking_type || '';
            const aOrder = BOOKING_SORT_ORDER[aType] ?? 99;
            const bOrder = BOOKING_SORT_ORDER[bType] ?? 99;
            return aOrder - bOrder;
        });

        // Step 4: Convert each record to FullCalendar event format
        const events = filteredRecords.map((r) => {
            return this.convertRecordToEvent(r);
        });

        return events;
    },

    // ── Pass eventOrder to FullCalendar to preserve array sort order ──
    get options() {
        const baseOptions = super.options;

        baseOptions.eventOrder = (a, b) => {
            return 0;
        };

        return baseOptions;
    },
});