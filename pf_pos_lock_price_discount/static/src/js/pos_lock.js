/** @odoo-module **/
import { Numpad } from "@point_of_sale/app/generic_components/numpad/numpad";
import { NumberPopup } from "@point_of_sale/app/utils/input_popups/number_popup";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { SelectionPopup } from "@point_of_sale/app/utils/input_popups/selection_popup";
import { user } from "@web/core/user";
import { TextInputPopup } from "@point_of_sale/app/utils/input_popups/text_input_popup";
import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { patch } from "@web/core/utils/patch";
import { reactive, onMounted } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { useService } from "@web/core/utils/hooks";

// ================== HELPER: Check if user is Manager ==================
let _managerStatusCache = null;

async function isManager(pos) {
    if (_managerStatusCache !== null) {
        return _managerStatusCache;
    }

    if (pos && pos.user && pos.user.role === "manager") {
        _managerStatusCache = true;
        return true;
    }

    if (pos && pos.user && pos.user.is_manager === true) {
        _managerStatusCache = true;
        return true;
    }

    try {
        const hasManagerGroup = await user.hasGroup("point_of_sale.group_pos_manager");
        _managerStatusCache = hasManagerGroup;

        if (hasManagerGroup) {
            console.log("Manager detected via point_of_sale.group_pos_manager group");
        } else {
            console.log("Regular user detected (point_of_sale.group_pos_user)");
        }
        return hasManagerGroup;
    } catch (error) {
        console.error("Error checking manager status:", error);
        _managerStatusCache = false;
        return false;
    }
}

function resetManagerCache() {
    _managerStatusCache = null;
}

// ================== HELPER: Barcode Authentication with Scan or Manual Entry ==================
async function authenticateWithBarcode(env, pos, title, expectedBarcode, fromTicketScreen = false) {
    if (!expectedBarcode) {
        env.services.dialog.add(AlertDialog, {
            body: _t("Barcode authentication is not configured."),
        });
        return false;
    }

    // Ask user: Scan or Manual Entry?
    let entryMethod = "";
    const methodPromise = new Promise((resolve) => {
        env.services.dialog.add(SelectionPopup, {
            title: _t("Choose Barcode Entry Method"),
            list: [
                { id: 'scan', item: 'Scan', label: _t('Scan Barcode') },
                { id: 'manual', item: 'Manual', label: _t('Enter Barcode Manually') }
            ],
            getPayload: (item) => {
                entryMethod = item;
                resolve(item);
                return item;
            },
        });
    });
    await methodPromise;

    if (!entryMethod) {
        return false;
    }

    let scannedBarcode = "";

    if (entryMethod === 'Scan') {
        // Initialize global barcode waiting flags
        pos.refundBarcodeWaiting = true;
        pos.refundBarcodeScanned = null;

        // Show ProductScreen for camera access (only if called from TicketScreen)
        if (fromTicketScreen) {
            pos.showScreen('ProductScreen');
            await new Promise(resolve => setTimeout(resolve, 300));
        }

        // Activate scanner
        const originalMobilePane = pos.mobile_pane;
        pos.scanning = true;
        pos.mobile_pane = 'right';

        env.services.notification.add(
            _t("Please scan the barcode"),
            {
                type: 'info',
                title: title,
            }
        );

        // Wait for barcode scan
        scannedBarcode = await new Promise((resolve) => {
            const timeoutId = setTimeout(() => {
                resolve(null);
            }, 30000); // 30 second timeout

            const checkInterval = setInterval(() => {
                if (pos.refundBarcodeScanned) {
                    clearTimeout(timeoutId);
                    clearInterval(checkInterval);
                    const result = pos.refundBarcodeScanned;
                    pos.refundBarcodeScanned = null;
                    resolve(result);
                }
            }, 100);
        });

        // Deactivate scanner
        pos.scanning = false;
        pos.mobile_pane = originalMobilePane;
        pos.refundBarcodeWaiting = false;

        // Return to TicketScreen if came from there
        if (fromTicketScreen && scannedBarcode) {
            pos.showScreen('TicketScreen');
            await new Promise(resolve => setTimeout(resolve, 200));
        }

        if (!scannedBarcode) {
            env.services.dialog.add(AlertDialog, {
                body: _t("Scan timeout or cancelled!"),
            });
            return false;
        }
    } else if (entryMethod === 'Manual') {
        // Manual barcode entry
        let barcodeBuffer = "";
        let resolveScan;

        const keydownHandler = function (e) {
            if (e.key === "Enter") {
                if (barcodeBuffer.length > 0) {
                    if (resolveScan) resolveScan(barcodeBuffer);
                    barcodeBuffer = "";
                    document.removeEventListener("keydown", keydownHandler);
                }
                e.preventDefault();
            } else if (e.key.length === 1) {
                barcodeBuffer += e.key;
            }
        };

        document.addEventListener("keydown", keydownHandler);

        scannedBarcode = await new Promise((resolve) => {
            resolveScan = resolve;
            env.services.dialog.add(TextInputPopup, {
                title: title,
                startingValue: "",
                getPayload: (value) => {
                    const val = value.trim();
                    resolve(val);
                    document.removeEventListener("keydown", keydownHandler);
                    return val;
                },
            });

            setTimeout(() => {
                const input = document.querySelector("main.modal-body textarea");
                if (input) input.focus();
            }, 50);
        });
    }

    // VALIDATE AGAINST SETTING LEVEL BARCODE

    if (scannedBarcode === expectedBarcode) {
        return true;
    } else {
        env.services.dialog.add(AlertDialog, {
            body: _t("Incorrect barcode! Access denied."),
            title: _t("Authorization Failed"),
        });
        return false;
    }
}

// ================== NumberPopup Patch ==================
patch(NumberPopup.prototype, {
    setup() {
        super.setup();
        document.addEventListener("keydown", (ev) => {
            if (ev.key === "Enter") {
                ev.preventDefault();
                ev.stopPropagation();
                this.confirm();
            }
        });
    },
});

// ================== TextInputPopup Patch ==================
patch(TextInputPopup.prototype, {
    setup() {
        const res = super.setup?.();
        this.pos = usePos();

        onMounted(() => {
            const textarea = document.querySelector("textarea.form-control");
            const title = this.props.title?.toLowerCase();

            if (title?.includes("price barcode") || title?.includes("discount barcode") ||
                title?.includes("refund barcode") || title?.includes("manager barcode") ||
                title?.includes("scan or enter") || title?.includes("enter barcode")) {
                if (textarea) {
                    const input = document.createElement("input");
                    input.type = "password";
                    input.className = textarea.className;
                    input.placeholder = textarea.placeholder || "Enter code";
                    input.value = textarea.value || "";

                    input.setAttribute("autocomplete", "one-time-code");
                    input.setAttribute("autocorrect", "off");
                    input.setAttribute("autocapitalize", "none");
                    input.setAttribute("spellcheck", "false");
                    input.setAttribute("data-lpignore", "true");
                    input.setAttribute("data-1p-ignore", "true");

                    this._customInput = input;
                    textarea.replaceWith(input);
                    input.focus();

                    input.addEventListener("keydown", (ev) => {
                        if (ev.key === "Enter") {
                            ev.preventDefault();
                            ev.stopPropagation();
                            this.confirm();
                        }
                    });
                }

                const footer = document.querySelector("footer");
                if (footer) {
                    const discardBtn = footer.querySelector("button.btn-secondary");
                    if (discardBtn && title?.includes("manager barcode")) {
                        discardBtn.addEventListener("click", (ev) => {
                            const order = this.pos.get_order();
                            const selectedLine = order?.get_selected_orderline();
                            if (selectedLine && selectedLine._originalQty !== undefined) {
                                try {
                                    selectedLine.set_quantity(selectedLine._originalQty);
                                    delete selectedLine._originalQty;
                                } catch (error) {
                                    console.error("Error restoring quantity:", error);
                                }
                            }
                            this.close();
                        });
                    } else if (discardBtn) {
                        discardBtn.remove();
                    }
                }

                const header = document.querySelector(".modal-header");
                if (header && title?.includes("manager barcode")) {
                    const closeBtn = header.querySelector("button.btn-close");
                    if (closeBtn) closeBtn.remove();
                }
            }
        });

        return res;
    },

    confirm() {
        const value = this._customInput
            ? this._customInput.value.trim()
            : this.inputValue?.trim?.() || "";

        const confirmed = !!value && value !== "";
        if (!confirmed) {
            this.env.services.dialog.add(AlertDialog, {
                body: _t("You must enter a value!"),
            });
            return;
        }

        if (this.props.getPayload) {
            const payload = this.props.getPayload(value);
            this.props.close({ confirmed: true, payload });
        } else {
            this.props.close({ confirmed: true, payload: value });
        }
    },
});

// ================== TicketScreen Patch - Refund with Barcode & Validation ==================
patch(TicketScreen.prototype, {
    async onDoRefund() {

        // VALIDATION: Check if any product is selected for refund
        const selectedOrder = this.getSelectedOrder();
        if (!selectedOrder) {
            this.env.services.dialog.add(AlertDialog, {
                body: _t("Please select an order first."),
                title: _t("No Order Selected"),
            });
            return;
        }

        const orderlines = selectedOrder.get_orderlines();
        let hasRefundQuantity = false;

        for (const line of orderlines) {
            const toRefundDetail = line.order_id?.uiState?.lineToRefund?.[line.uuid];
            if (toRefundDetail?.qty && !this.pos.isProductQtyZero(toRefundDetail.qty)) {
                hasRefundQuantity = true;
                break;
            }
        }

        if (!hasRefundQuantity) {
            this.env.services.dialog.add(AlertDialog, {
                body: _t("Please select at least one product quantity to refund."),
                title: _t("No Product Selected"),
            });
            return;
        }

        // Check if manager is logged in
        const userIsManager = await isManager(this.pos);

        if (userIsManager) {
            return super.onDoRefund();
        }

        // Check if barcode refund lock is enabled
        const refundLockEnabled = this.pos.config.allow_barcode_refund_lock;
        const expectedRefundBarcode = this.pos.config.refund_lock_barcode_code;

        console.log('Refund lock settings:', {
            refundLockEnabled,
            expectedRefundBarcode
        });

        if (refundLockEnabled && expectedRefundBarcode) {
            // Pass fromTicketScreen = true to enable screen switching
            const success = await authenticateWithBarcode(
                this.env,
                this.pos,
                _t("Manager Barcode for Refund"),
                expectedRefundBarcode,
                true  // This enables ProductScreen redirect
            );

            if (!success) {
                return false;
            }
        } else {
            // If barcode not configured, check user group permission
            const hasRefundAccess = await user.hasGroup("pf_pos_lock_price_discount.group_pos_return_and_refunds");
            if (!hasRefundAccess) {
                this.env.services.dialog.add(AlertDialog, {
                    body: _t("You do not have permission to process refunds. Only managers can refund."),
                });
                return;
            }
        }

        return super.onDoRefund();
    },
});

// ================== ControlButtons Patch - Refund with Barcode & Validation ==================
patch(ControlButtons.prototype, {
    async clickRefund() {

        // Check if any product is selected for refund
        const order = this.pos.get_order();
        if (!order) {
            this.env.services.dialog.add(AlertDialog, {
                body: _t("No order found."),
                title: _t("No Order"),
            });
            return;
        }

        const orderlines = order.get_orderlines();
        let hasRefundQuantity = false;

        for (const line of orderlines) {
            const toRefundDetail = line.order_id?.uiState?.lineToRefund?.[line.uuid];
            if (toRefundDetail?.qty && !this.pos.isProductQtyZero(toRefundDetail.qty)) {
                hasRefundQuantity = true;
                break;
            }
        }

        if (!hasRefundQuantity) {
            this.env.services.dialog.add(AlertDialog, {
                body: _t("Please select at least one product quantity to refund."),
                title: _t("No Product Selected"),
            });
            return;
        }

        // Check if manager is logged in
        const userIsManager = await isManager(this.pos);

        if (userIsManager) {
            return super.clickRefund();
        }

        // Check if barcode refund lock is enabled
        const refundLockEnabled = this.pos.config.allow_barcode_refund_lock;
        const expectedRefundBarcode = this.pos.config.refund_lock_barcode_code;

        if (refundLockEnabled && expectedRefundBarcode) {
            const success = await authenticateWithBarcode(
                this.env,
                this.pos,
                _t("Manager Barcode for Refund"),
                expectedRefundBarcode,
                false  // ControlButtons is already on ProductScreen
            );

            if (!success) {
                return false;
            }
        } else {
            // If barcode not configured, check user group permission
            const hasRefundAccess = await user.hasGroup("pf_pos_lock_price_discount.group_pos_return_and_refunds");
            if (!hasRefundAccess) {
                this.env.services.dialog.add(AlertDialog, {
                    body: _t("You do not have permission to process refunds. Only managers can refund."),
                });
                return;
            }
        }

        return super.clickRefund();
    },
});

// ================== PosLockNumpad Class ==================
class PosLockNumpad extends Numpad {
    static template = Numpad.template;
    static props = {
        ...Numpad.props,
        mode: String,
        env: Object,
    };

    setup() {
        super.setup();
        this.pos = this.env.pos;
        this.state = reactive({ mode: this.props.mode || "quantity" });
        this.dialog = useService("dialog");
    }

    async changeMode(mode) {
        try {
            if (!this.pos || !this.pos.config) {
                throw new Error('POS configuration is not available');
            }

            //If manager is logged in, bypass all locks
            const userIsManager = await isManager(this.pos);

            if (userIsManager) {
                this.state.mode = mode;
                return true;
            }

            // Handle "Backspace" (Remove from cart)
            if (mode === "Backspace") {
                const managerLockEnabled = this.pos.config.allow_barcode_manager_lock;
                const expectedManagerBarcode = this.pos.config.manager_lock_barcode_code;

                if (!managerLockEnabled || !expectedManagerBarcode) {
                    // If manager lock not configured, deny access
                    this.env.services.dialog.add(AlertDialog, {
                        body: _t("Only a manager can remove items from the cart."),
                    });
                    return false;
                }

                const success = await authenticateWithBarcode(
                    this.env,
                    this.pos,
                    _t("Scan Manager Barcode"),
                    expectedManagerBarcode,
                    false
                );

                if (success) {
                    this.state.mode = mode;
                    return true;
                } else {
                    return false;
                }
            }

            // Handle Price/Discount locks
            if (mode === "discount" || mode === "price") {
                const lockField = mode === "discount" ? "lock_discount" : "lock_price";
                const passwordField = mode === "discount" ? "discount_lock_password" : "price_lock_password";
                const barcodeField = mode === "discount" ? "discount_lock_barcode_code" : "price_lock_barcode_code";
                const allowBarcodeField = mode === "discount" ? this.pos.config.allow_barcode_discount_lock : this.pos.config.allow_barcode_price_lock;

                const isLockEnabled = this.pos.config[lockField] === true;
                const expectedPassword = this.pos.config[passwordField] || null;
                const expectedBarcode = this.pos.config[barcodeField] || null;

                if (!isLockEnabled && !allowBarcodeField) {
                    this.state.mode = mode;
                    return true;
                }

                const showBarcodeOption = (
                    (mode === 'price' && expectedBarcode && this.pos.config.allow_barcode_price_lock) ||
                    (mode === 'discount' && expectedBarcode && this.pos.config.allow_barcode_discount_lock)
                );

                const showPinOption = (
                    (mode === 'price' && this.pos.config.lock_price) ||
                    (mode === 'discount' && this.pos.config.lock_discount)
                );

                // If both PIN and Barcode are enabled, show selection popup
                if (showPinOption && showBarcodeOption) {
                    const selectionOptions = [
                        { id: 'pin', item: 'PIN', label: _t('Enter PIN') },
                        { id: 'barcode', item: 'Barcode', label: _t('Scan Barcode') }
                    ];

                    let selectedMethod = "";
                    const selectionPromise = new Promise((resolve) => {
                        this.env.services.dialog.add(SelectionPopup, {
                            title: _t(`Select ${mode} authentication method`),
                            list: selectionOptions,
                            getPayload: (item) => {
                                selectedMethod = item;
                                resolve(item);
                                return item;
                            },
                        });
                    });
                    await selectionPromise;

                    if (!selectedMethod) {
                        return false;
                    }

                    if (selectedMethod === 'PIN') {
                        if (!expectedPassword) {
                            this.env.services.dialog.add(AlertDialog, {
                                body: _t("PIN authentication is not configured."),
                            });
                            return false;
                        }

                        let enteredPassword = "";
                        const dialogPromise = new Promise((resolve) => {
                            this.env.services.dialog.add(NumberPopup, {
                                title: _t(`Enter ${mode} lock PIN`),
                                startingValue: "",
                                formatDisplayedValue: (value) => value.replace(/./g, "•"),
                                getPayload: (value) => {
                                    enteredPassword = typeof value === 'string' ? value : String(value);
                                    resolve(enteredPassword);
                                    return enteredPassword;
                                },
                            });
                        });
                        await dialogPromise;

                        if (enteredPassword === expectedPassword) {
                            this.state.mode = mode;
                            return true;
                        } else {
                            this.env.services.dialog.add(AlertDialog, {
                                body: _t("Incorrect PIN! Please try again."),
                            });
                            return false;
                        }
                    } else if (selectedMethod === 'Barcode') {
                        const success = await authenticateWithBarcode(
                            this.env,
                            this.pos,
                            _t(`Scan or enter ${mode} barcode`),
                            expectedBarcode,
                            false
                        );

                        if (success) {
                            this.state.mode = mode;
                            return true;
                        }
                        return false;
                    }
                }
                // Only PIN is enabled
                else if (showPinOption && !showBarcodeOption) {
                    if (!expectedPassword) {
                        this.env.services.dialog.add(AlertDialog, {
                            body: _t("PIN authentication is not configured."),
                        });
                        return false;
                    }

                    let enteredPassword = "";
                    const dialogPromise = new Promise((resolve) => {
                        this.env.services.dialog.add(NumberPopup, {
                            title: _t(`Enter ${mode} lock PIN`),
                            startingValue: "",
                            formatDisplayedValue: (value) => value.replace(/./g, "•"),
                            getPayload: (value) => {
                                enteredPassword = typeof value === 'string' ? value : String(value);
                                resolve(enteredPassword);
                                return enteredPassword;
                            },
                        });
                    });
                    await dialogPromise;

                    if (enteredPassword === expectedPassword) {
                        this.state.mode = mode;
                        return true;
                    } else {
                        this.env.services.dialog.add(AlertDialog, {
                            body: _t("Incorrect PIN! Please try again."),
                        });
                        return false;
                    }
                }
                // Only Barcode is enabled
                else if (!showPinOption && showBarcodeOption) {
                    const success = await authenticateWithBarcode(
                        this.env,
                        this.pos,
                        _t(`Scan or enter ${mode} barcode`),
                        expectedBarcode,
                        false
                    );

                    if (success) {
                        this.state.mode = mode;
                        return true;
                    }
                    return false;
                }
            }

            this.state.mode = mode;
            return true;

        } catch (error) {
            console.error("Authentication error:", error);
            this.env.services.dialog.add(AlertDialog, {
                body: _t("An error occurred while processing the authentication"),
            });
            return false;
        }
    }
}

// ================== ProductScreen Patch ==================
patch(ProductScreen.prototype, {
    setup() {
        super.setup();
        this.numpadInstance = new PosLockNumpad(this, {
            ...this.props,
            mode: "quantity",
            env: {
                ...this.env,
                pos: this.pos,
                services: this.env.services,
            },
        });

        this.numpadInstance.env = this.env;
        this.numpadInstance.pos = this.pos;
        this.numpadInstance.state = reactive({ mode: "quantity" });
        this.components = { ...this.components, Numpad: PosLockNumpad };

        // Initialize refund barcode flags
        if (!this.pos.refundBarcodeWaiting) {
            this.pos.refundBarcodeWaiting = false;
            this.pos.refundBarcodeScanned = null;
        }

        // Setup custom barcode handler for refund authentication
        const originalBarcodeHandlers = this.barcodeHandlers || {};
        this.barcodeHandlers = {
            ...originalBarcodeHandlers,
            employee: this._barcodeEmployeeAction.bind(this),
        };

        const pos = this.pos;

        function backspaceListener(ev) {
            if (ev.key === "Backspace" || ev.key === "Delete") {
                const activeButton = document.querySelector(".numpad-button.btn.active");
                const activeElement = document.activeElement;

                if (activeButton?.value === "price" || activeButton?.value === "discount" ||
                    activeElement?.value === "4" || activeElement?.className === "btn btn-primary btn-lg lh-lg o-default-button me-2") {
                    return;
                }

                if (activeButton?.value === "Qty") {
                    ev.preventDefault();
                    ev.stopPropagation();
                    return;
                }
            }
        }
        document.addEventListener("keyup", backspaceListener);
    },

    async _barcodeEmployeeAction(code) {
        const barcodeValue = code.code || code.base_code || code;

        // REFUND barcode capture (highest priority!)
        if (this.pos.refundBarcodeWaiting) {
            this.pos.refundBarcodeScanned = barcodeValue;
            this.pos.scanning = false;
            this.pos.refundBarcodeWaiting = false;
            return true;
        }

        return false;
    },

    async _barcodeProductAction(code) {

        // Check if we're waiting for REFUND barcode
        if (this.pos.refundBarcodeWaiting) {
            await this._barcodeEmployeeAction(code);
            return;
        }

        // Otherwise, handle as normal product scan
        return super._barcodeProductAction(code);
    },

    async onNumpadClick(buttonValue) {
        const order = this.currentOrder;
        const selectedLine = order?.get_selected_orderline();

        if (buttonValue === "Backspace" && selectedLine) {

            const activeButton = document.querySelector(".numpad-button.btn.active");

            // If in price or discount mode, handle normally
            if (activeButton?.value === "price" || activeButton?.value === "discount") {
                return super.onNumpadClick(buttonValue);
            }

            // If manager, allow remove without barcode
            const userIsManager = await isManager(this.pos);

            // Check if in Qty mode (attempting to remove from cart)
            if (activeButton?.value === 'Qty') {
                if (userIsManager) {
                    // Manager is logged in, allow removal without authentication

                    order.removeOrderline(selectedLine);

                    const nextLine = order.get_selected_orderline() ||
                        (order.orderlines && order.orderlines.length > 0 ? order.orderlines.at(0) : null);

                    if (nextLine && nextLine !== selectedLine) {
                        order.select_orderline(nextLine);
                    }
                    return;
                } else {
                    //Regular user - check if manager lock is enabled
                    const managerLockEnabled = this.pos.config.allow_barcode_manager_lock;
                    const expectedManagerBarcode = this.pos.config.manager_lock_barcode_code;

                    if (managerLockEnabled && expectedManagerBarcode) {

                        // Store original quantity before attempting removal
                        if (selectedLine._originalQty === undefined) {
                            selectedLine._originalQty = selectedLine.get_quantity();
                        }

                        // Request barcode authentication
                        const success = await this.numpadInstance.changeMode("Backspace");

                        if (success) {

                            // Remove the item from cart
                            order.removeOrderline(selectedLine);

                            const nextLine = order.get_selected_orderline() ||
                                (order.orderlines && order.orderlines.length > 0 ? order.orderlines.at(0) : null);

                            if (nextLine && nextLine !== selectedLine) {
                                order.select_orderline(nextLine);
                            }

                            return;
                        } else {
                            // Restore original quantity if authentication failed and line still exists
                            try {
                                if (selectedLine && selectedLine._originalQty !== undefined &&
                                    order.orderlines.includes(selectedLine)) {
                                    selectedLine.set_quantity(selectedLine._originalQty);
                                    delete selectedLine._originalQty;
                                }
                            } catch (error) {
                                console.error("Error restoring quantity:", error);
                            }
                            return false;
                        }
                    } else {
                        // Manager lock not enabled, show permission error
                        this.env.services.dialog.add(AlertDialog, {
                            body: _t("Only a manager can remove items from the cart. You do not have permission."),
                        });
                        return false;
                    }
                }
            }

            // Handle quantity reduction (when quantity becomes zero)
            if (selectedLine._originalQty === undefined) {
                selectedLine._originalQty = selectedLine.get_quantity();
            }

            if (selectedLine && selectedLine.get_quantity() === 0 && !userIsManager) {
                const success = await this.numpadInstance.changeMode("Backspace");

                if (success) {
                    order.removeOrderline(selectedLine);

                    const nextLine = order.get_selected_orderline() ||
                        (order.orderlines && order.orderlines.length > 0 ? order.orderlines.at(0) : null);

                    if (nextLine) {
                        order.select_orderline(nextLine);
                    }

                    this.state.numpadMode = buttonValue;
                    this.numpadInstance.state.mode = buttonValue;
                    return super.onNumpadClick(buttonValue);
                } else {
                    try {
                        if (selectedLine && selectedLine._originalQty !== undefined &&
                            order.orderlines.includes(selectedLine)) {
                            selectedLine.set_quantity(selectedLine._originalQty);
                            delete selectedLine._originalQty;
                        }
                    } catch (error) {
                        console.error("Error restoring quantity:", error);
                    }
                    return false;
                }
            }

            return super.onNumpadClick(buttonValue);
        }

        // Handle discount and price locks
        const lockedModes = ["discount", "price"];
        if (lockedModes.includes(buttonValue)) {
            const success = await this.numpadInstance.changeMode(buttonValue);
            if (success) {
                this.state.numpadMode = buttonValue;
                this.numpadInstance.state.mode = buttonValue;
                return super.onNumpadClick(buttonValue);
            } else {
                console.log(`Mode ${buttonValue} change failed or was canceled`);
            }
        } else {
            return super.onNumpadClick(buttonValue);
        }
    },
});


///** @odoo-module **/
//import { Numpad } from "@point_of_sale/app/generic_components/numpad/numpad";
//import { NumberPopup } from "@point_of_sale/app/utils/input_popups/number_popup";
//import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
//import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
//import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
//import { SelectionPopup } from "@point_of_sale/app/utils/input_popups/selection_popup";
//import { user } from "@web/core/user";
//import { TextInputPopup } from "@point_of_sale/app/utils/input_popups/text_input_popup";
//import { TicketScreen } from "@point_of_sale/app/screens/ticket_screen/ticket_screen";
//import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
//import { patch } from "@web/core/utils/patch";
//import { reactive, onMounted } from "@odoo/owl";
//import { _t } from "@web/core/l10n/translation";
//import { usePos } from "@point_of_sale/app/store/pos_hook";
//import { useService } from "@web/core/utils/hooks";
//
//// ================== HELPER: Check if user is Manager ==================
//let _managerStatusCache = null;
//
//async function isManager(pos) {
//    if (_managerStatusCache !== null) {
//        return _managerStatusCache;
//    }
//
//    if (pos && pos.user && pos.user.role === "manager") {
//        _managerStatusCache = true;
//        return true;
//    }
//
//    if (pos && pos.user && pos.user.is_manager === true) {
//        _managerStatusCache = true;
//        return true;
//    }
//
//    try {
//        const hasManagerGroup = await user.hasGroup("point_of_sale.group_pos_manager");
//        _managerStatusCache = hasManagerGroup;
//
//        if (hasManagerGroup) {
//            console.log("Manager detected via point_of_sale.group_pos_manager group");
//        } else {
//            console.log("Regular user detected (point_of_sale.group_pos_user)");
//        }
//        return hasManagerGroup;
//    } catch (error) {
//        console.error("Error checking manager status:", error);
//        _managerStatusCache = false;
//        return false;
//    }
//}
//
//function resetManagerCache() {
//    _managerStatusCache = null;
//}
//
//// ================== HELPER: Barcode Authentication ==================
//async function authenticateWithBarcode(env, title, expectedBarcode) {
//    if (!expectedBarcode) {
//        env.services.dialog.add(AlertDialog, {
//            body: _t("Barcode authentication is not configured."),
//        });
//        return false;
//    }
//
//    let barcodeBuffer = "";
//    let resolveScan;
//
//    const keydownHandler = function (e) {
//        if (e.key === "Enter") {
//            if (barcodeBuffer.length > 0) {
//                if (resolveScan) resolveScan(barcodeBuffer);
//                barcodeBuffer = "";
//                document.removeEventListener("keydown", keydownHandler);
//            }
//            e.preventDefault();
//        } else if (e.key.length === 1) {
//            barcodeBuffer += e.key;
//        }
//    };
//
//    document.addEventListener("keydown", keydownHandler);
//
//    const enteredBarcode = await new Promise((resolve) => {
//        resolveScan = resolve;
//        env.services.dialog.add(TextInputPopup, {
//            title: title,
//            startingValue: "",
//            getPayload: (value) => {
//                const val = value.trim();
//                resolve(val);
//                document.removeEventListener("keydown", keydownHandler);
//                return val;
//            },
//        });
//
//        setTimeout(() => {
//            const input = document.querySelector("main.modal-body textarea");
//            if (input) input.focus();
//        }, 50);
//    });
//
//    if (enteredBarcode === expectedBarcode) {
//        return true;
//    } else {
//        env.services.dialog.add(AlertDialog, {
//            body: _t("Incorrect barcode! Please try again."),
//        });
//        return false;
//    }
//}
//
//// ================== NumberPopup Patch ==================
//patch(NumberPopup.prototype, {
//    setup() {
//        super.setup();
//        document.addEventListener("keydown", (ev) => {
//            if (ev.key === "Enter") {
//                ev.preventDefault();
//                ev.stopPropagation();
//                this.confirm();
//            }
//        });
//    },
//});
//
//// ================== TextInputPopup Patch ==================
//patch(TextInputPopup.prototype, {
//    setup() {
//        const res = super.setup?.();
//        this.pos = usePos();
//
//        onMounted(() => {
//            const textarea = document.querySelector("textarea.form-control");
//            const title = this.props.title?.toLowerCase();
//
//            if (title?.includes("price barcode") || title?.includes("discount barcode") ||
//                title?.includes("refund barcode") || title?.includes("manager barcode")) {
//                if (textarea) {
//                    const input = document.createElement("input");
//                    input.type = "password";
//                    input.className = textarea.className;
//                    input.placeholder = textarea.placeholder || "Enter code";
//                    input.value = textarea.value || "";
//
//                    input.setAttribute("autocomplete", "one-time-code");
//                    input.setAttribute("autocorrect", "off");
//                    input.setAttribute("autocapitalize", "none");
//                    input.setAttribute("spellcheck", "false");
//                    input.setAttribute("data-lpignore", "true");
//                    input.setAttribute("data-1p-ignore", "true");
//
//                    this._customInput = input;
//                    textarea.replaceWith(input);
//                    input.focus();
//
//                    input.addEventListener("keydown", (ev) => {
//                        if (ev.key === "Enter") {
//                            ev.preventDefault();
//                            ev.stopPropagation();
//                            this.confirm();
//                        }
//                    });
//                }
//
//                const footer = document.querySelector("footer");
//                if (footer) {
//                    const discardBtn = footer.querySelector("button.btn-secondary");
//                    if (discardBtn && title?.includes("manager barcode")) {
//                        discardBtn.addEventListener("click", (ev) => {
//                            const order = this.pos.get_order();
//                            const selectedLine = order?.get_selected_orderline();
//                            if (selectedLine && selectedLine._originalQty !== undefined) {
//                                try {
//                                    selectedLine.set_quantity(selectedLine._originalQty);
//                                    delete selectedLine._originalQty;
//                                } catch (error) {
//                                    console.error("Error restoring quantity:", error);
//                                }
//                            }
//                            this.close();
//                        });
//                    } else if (discardBtn) {
//                        discardBtn.remove();
//                    }
//                }
//
//                const header = document.querySelector(".modal-header");
//                if (header && title?.includes("manager barcode")) {
//                    const closeBtn = header.querySelector("button.btn-close");
//                    if (closeBtn) closeBtn.remove();
//                }
//            }
//        });
//
//        return res;
//    },
//
//    confirm() {
//        const value = this._customInput
//            ? this._customInput.value.trim()
//            : this.inputValue?.trim?.() || "";
//
//        const confirmed = !!value && value !== "";
//        if (!confirmed) {
//            this.env.services.dialog.add(AlertDialog, {
//                body: _t("You must enter a value!"),
//            });
//            return;
//        }
//
//        if (this.props.getPayload) {
//            const payload = this.props.getPayload(value);
//            this.props.close({ confirmed: true, payload });
//        } else {
//            this.props.close({ confirmed: true, payload: value });
//        }
//    },
//});
//
//// ================== TicketScreen Patch - Refund with Barcode ==================
//patch(TicketScreen.prototype, {
//    async onDoRefund() {
//        // Check if manager is logged in
//        const userIsManager = await isManager(this.pos);
//
//        if (userIsManager) {
//            return super.onDoRefund();
//        }
//
//        //Check if barcode refund lock is enabled
//        const refundLockEnabled = this.pos.config.allow_barcode_refund_lock;
//        const expectedRefundBarcode = this.pos.config.refund_lock_barcode_code;
//
//        if (refundLockEnabled && expectedRefundBarcode) {
//            const success = await authenticateWithBarcode(
//                this.env,
//                _t("Scan Manager Barcode for Refund"),
//                expectedRefundBarcode
//            );
//
//            if (!success) {
//                return false;
//            }
//        } else {
//            // If barcode not configured, check user group permission
//            const hasRefundAccess = await user.hasGroup("pf_pos_lock_price_discount.group_pos_return_and_refunds");
//            if (!hasRefundAccess) {
//                this.env.services.dialog.add(AlertDialog, {
//                    body: _t("You do not have permission to process refunds. Only managers can refund."),
//                });
//                return;
//            }
//        }
//
//        return super.onDoRefund();
//    },
//});
//
//// ================== ControlButtons Patch - Refund with Barcode ==================
//patch(ControlButtons.prototype, {
//    async clickRefund() {
//        // Check if manager is logged in
//        const userIsManager = await isManager(this.pos);
//
//        if (userIsManager) {
//            return super.clickRefund();
//        }
//
//        // Check if barcode refund lock is enabled
//        const refundLockEnabled = this.pos.config.allow_barcode_refund_lock;
//        const expectedRefundBarcode = this.pos.config.refund_lock_barcode_code;
//
//        if (refundLockEnabled && expectedRefundBarcode) {
//            const success = await authenticateWithBarcode(
//                this.env,
//                _t("Scan Manager Barcode for Refund"),
//                expectedRefundBarcode
//            );
//
//            if (!success) {
//                return false;
//            }
//        } else {
//            // If barcode not configured, check user group permission
//            const hasRefundAccess = await user.hasGroup("pf_pos_lock_price_discount.group_pos_return_and_refunds");
//            if (!hasRefundAccess) {
//                this.env.services.dialog.add(AlertDialog, {
//                    body: _t("You do not have permission to process refunds. Only managers can refund."),
//                });
//                return;
//            }
//        }
//
//        return super.clickRefund();
//    },
//});
//
//// ================== PosLockNumpad Class ==================
//class PosLockNumpad extends Numpad {
//    static template = Numpad.template;
//    static props = {
//        ...Numpad.props,
//        mode: String,
//        env: Object,
//    };
//
//    setup() {
//        super.setup();
//        this.pos = this.env.pos;
//        this.state = reactive({ mode: this.props.mode || "quantity" });
//        this.dialog = useService("dialog");
//    }
//
//    async changeMode(mode) {
//        try {
//            if (!this.pos || !this.pos.config) {
//                throw new Error('POS configuration is not available');
//            }
//
//            //If manager is logged in, bypass all locks
//            const userIsManager = await isManager(this.pos);
//
//            if (userIsManager) {
//                this.state.mode = mode;
//                return true;
//            }
//
//            // Handle "Backspace" (Remove from cart)
//            if (mode === "Backspace") {
//                const managerLockEnabled = this.pos.config.allow_barcode_manager_lock;
//                const expectedManagerBarcode = this.pos.config.manager_lock_barcode_code;
//
//                if (!managerLockEnabled || !expectedManagerBarcode) {
//                    // If manager lock not configured, deny access
//                    this.env.services.dialog.add(AlertDialog, {
//                        body: _t("Only a manager can remove items from the cart."),
//                    });
//                    return false;
//                }
//
//                const success = await authenticateWithBarcode(
//                    this.env,
//                    _t("Scan Manager Barcode"),
//                    expectedManagerBarcode
//                );
//
//                if (success) {
//                    this.state.mode = mode;
//                    return true;
//                } else {
//                    return false;
//                }
//            }
//
//            // Handle Price/Discount locks
//            if (mode === "discount" || mode === "price") {
//                const lockField = mode === "discount" ? "lock_discount" : "lock_price";
//                const passwordField = mode === "discount" ? "discount_lock_password" : "price_lock_password";
//                const barcodeField = mode === "discount" ? "discount_lock_barcode_code" : "price_lock_barcode_code";
//                const allowBarcodeField = mode === "discount" ? this.pos.config.allow_barcode_discount_lock : this.pos.config.allow_barcode_price_lock;
//
//                const isLockEnabled = this.pos.config[lockField] === true;
//                const expectedPassword = this.pos.config[passwordField] || null;
//                const expectedBarcode = this.pos.config[barcodeField] || null;
//
//                if (!isLockEnabled && !allowBarcodeField) {
//                    this.state.mode = mode;
//                    return true;
//                }
//
//                const showBarcodeOption = (
//                    (mode === 'price' && expectedBarcode && this.pos.config.allow_barcode_price_lock) ||
//                    (mode === 'discount' && expectedBarcode && this.pos.config.allow_barcode_discount_lock)
//                );
//
//                const showPinOption = (
//                    (mode === 'price' && this.pos.config.lock_price) ||
//                    (mode === 'discount' && this.pos.config.lock_discount)
//                );
//
//                const selectionOptions = [];
//                if (showPinOption) {
//                    selectionOptions.push({ id: 'pin', item: 'PIN', label: _t('Enter PIN') });
//                }
//                if (showBarcodeOption) {
//                    selectionOptions.push({ id: 'barcode', item: 'Barcode', label: _t('Scan Barcode') });
//                }
//
//                let selectedMethod = "";
//                const selectionPromise = new Promise((resolve) => {
//                    this.env.services.dialog.add(SelectionPopup, {
//                        title: _t(`Select ${mode} authentication method`),
//                        list: selectionOptions,
//                        getPayload: (item) => {
//                            selectedMethod = item;
//                            resolve(item);
//                            return item;
//                        },
//                    });
//                });
//                await selectionPromise;
//
//                if (!selectedMethod) {
//                    return false;
//                }
//
//                if (selectedMethod === 'PIN') {
//                    if (!expectedPassword) {
//                        this.env.services.dialog.add(AlertDialog, {
//                            body: _t("PIN authentication is not configured."),
//                        });
//                        return false;
//                    }
//
//                    let enteredPassword = "";
//                    const dialogPromise = new Promise((resolve) => {
//                        this.env.services.dialog.add(NumberPopup, {
//                            title: _t(`Enter ${mode} lock PIN`),
//                            startingValue: "",
//                            formatDisplayedValue: (value) => value.replace(/./g, "•"),
//                            getPayload: (value) => {
//                                enteredPassword = typeof value === 'string' ? value : String(value);
//                                resolve(enteredPassword);
//                                return enteredPassword;
//                            },
//                        });
//                    });
//                    await dialogPromise;
//
//                    if (enteredPassword === expectedPassword) {
//                        this.state.mode = mode;
//                        return true;
//                    } else {
//                        this.env.services.dialog.add(AlertDialog, {
//                            body: _t("Incorrect PIN! Please try again."),
//                        });
//                        return false;
//                    }
//                } else if (selectedMethod === 'Barcode') {
//                    const success = await authenticateWithBarcode(
//                        this.env,
//                        _t(`Scan or enter ${mode} barcode`),
//                        expectedBarcode
//                    );
//
//                    if (success) {
//                        this.state.mode = mode;
//                        return true;
//                    }
//                    return false;
//                }
//            }
//
//            this.state.mode = mode;
//            return true;
//
//        } catch (error) {
//            console.error("Authentication error:", error);
//            this.env.services.dialog.add(AlertDialog, {
//                body: _t("An error occurred while processing the authentication"),
//            });
//            return false;
//        }
//    }
//}
//
//// ================== ProductScreen Patch ==================
//patch(ProductScreen.prototype, {
//    setup() {
//        super.setup();
//        this.numpadInstance = new PosLockNumpad(this, {
//            ...this.props,
//            mode: "quantity",
//            env: {
//                ...this.env,
//                pos: this.pos,
//                services: this.env.services,
//            },
//        });
//
//        this.numpadInstance.env = this.env;
//        this.numpadInstance.pos = this.pos;
//        this.numpadInstance.state = reactive({ mode: "quantity" });
//        this.components = { ...this.components, Numpad: PosLockNumpad };
//
//        const pos = this.pos;
//
//        function backspaceListener(ev) {
//            if (ev.key === "Backspace" || ev.key === "Delete") {
//                const activeButton = document.querySelector(".numpad-button.btn.active");
//                const activeElement = document.activeElement;
//
//                if (activeButton?.value === "price" || activeButton?.value === "discount" ||
//                    activeElement?.value === "4" || activeElement?.className === "btn btn-primary btn-lg lh-lg o-default-button me-2") {
//                    return;
//                }
//
//                if (activeButton?.value === "Qty") {
//                    ev.preventDefault();
//                    ev.stopPropagation();
//                    return;
//                }
//            }
//        }
//        document.addEventListener("keyup", backspaceListener);
//    },
//
//    async onNumpadClick(buttonValue) {
//        const order = this.currentOrder;
//        const selectedLine = order?.get_selected_orderline();
//
//        if (buttonValue === "Backspace" && selectedLine) {
//
//            const activeButton = document.querySelector(".numpad-button.btn.active");
//
//            // If in price or discount mode, handle normally
//            if (activeButton?.value === "price" || activeButton?.value === "discount") {
//                return super.onNumpadClick(buttonValue);
//            }
//
//            // If manager, allow remove without barcode
//            const userIsManager = await isManager(this.pos);
//
//            // Check if in Qty mode (attempting to remove from cart)
//            if (activeButton?.value === 'Qty') {
//                if (userIsManager) {
//                    // Manager is logged in, allow removal without authentication
//
//                    order.removeOrderline(selectedLine);
//
//                    const nextLine = order.get_selected_orderline() ||
//                        (order.orderlines && order.orderlines.length > 0 ? order.orderlines.at(0) : null);
//
//                    if (nextLine && nextLine !== selectedLine) {
//                        order.select_orderline(nextLine);
//                    }
//                    return;
//                } else {
//                    //Regular user - check if manager lock is enabled
//                    const managerLockEnabled = this.pos.config.allow_barcode_manager_lock;
//                    const expectedManagerBarcode = this.pos.config.manager_lock_barcode_code;
//
//                    if (managerLockEnabled && expectedManagerBarcode) {
//
//                        // Store original quantity before attempting removal
//                        if (selectedLine._originalQty === undefined) {
//                            selectedLine._originalQty = selectedLine.get_quantity();
//                        }
//
//                        // Request barcode authentication
//                        const success = await this.numpadInstance.changeMode("Backspace");
//
//                        if (success) {
//
//                            // Remove the item from cart
//                            order.removeOrderline(selectedLine);
//
//                            const nextLine = order.get_selected_orderline() ||
//                                (order.orderlines && order.orderlines.length > 0 ? order.orderlines.at(0) : null);
//
//                            if (nextLine && nextLine !== selectedLine) {
//                                order.select_orderline(nextLine);
//                            }
//
//                            return;
//                        } else {
//                            // Restore original quantity if authentication failed and line still exists
//                            try {
//                                if (selectedLine && selectedLine._originalQty !== undefined &&
//                                    order.orderlines.includes(selectedLine)) {
//                                    selectedLine.set_quantity(selectedLine._originalQty);
//                                    delete selectedLine._originalQty;
//                                }
//                            } catch (error) {
//                                console.error("Error restoring quantity:", error);
//                            }
//                            return false;
//                        }
//                    } else {
//                        // Manager lock not enabled, show permission error
//                        this.env.services.dialog.add(AlertDialog, {
//                            body: _t("Only a manager can remove items from the cart. You do not have permission."),
//                        });
//                        return false;
//                    }
//                }
//            }
//
//            // Handle quantity reduction (when quantity becomes zero)
//            if (selectedLine._originalQty === undefined) {
//                selectedLine._originalQty = selectedLine.get_quantity();
//            }
//
//            if (selectedLine && selectedLine.get_quantity() === 0 && !userIsManager) {
//                const success = await this.numpadInstance.changeMode("Backspace");
//
//                if (success) {
//                    order.removeOrderline(selectedLine);
//
//                    const nextLine = order.get_selected_orderline() ||
//                        (order.orderlines && order.orderlines.length > 0 ? order.orderlines.at(0) : null);
//
//                    if (nextLine) {
//                        order.select_orderline(nextLine);
//                    }
//
//                    this.state.numpadMode = buttonValue;
//                    this.numpadInstance.state.mode = buttonValue;
//                    return super.onNumpadClick(buttonValue);
//                } else {
//                    try {
//                        if (selectedLine && selectedLine._originalQty !== undefined &&
//                            order.orderlines.includes(selectedLine)) {
//                            selectedLine.set_quantity(selectedLine._originalQty);
//                            delete selectedLine._originalQty;
//                        }
//                    } catch (error) {
//                        console.error("Error restoring quantity:", error);
//                    }
//                    return false;
//                }
//            }
//
//            return super.onNumpadClick(buttonValue);
//        }
//
//        // Handle discount and price locks
//        const lockedModes = ["discount", "price"];
//        if (lockedModes.includes(buttonValue)) {
//            const success = await this.numpadInstance.changeMode(buttonValue);
//            if (success) {
//                this.state.numpadMode = buttonValue;
//                this.numpadInstance.state.mode = buttonValue;
//                return super.onNumpadClick(buttonValue);
//            } else {
//                console.log(`Mode ${buttonValue} change failed or was canceled`);
//            }
//        } else {
//            return super.onNumpadClick(buttonValue);
//        }
//    },
//});

