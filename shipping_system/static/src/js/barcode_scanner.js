/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class BarcodeScannerWidget extends Component {
    static template = "shipping_system.BarcodeScannerWidget";

    static props = {
        record: { type: Object, optional: true },
        readonly: { type: Boolean, optional: true },
        name: { type: String, optional: true },
        type: { type: String, optional: true },
        id: { type: String, optional: true },
        class: { type: String, optional: true },
        "*": true,
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.scannerContainerRef = useRef("scannerContainer");

        this.__destroyed = false;
        this._onDetectedHandler = null;
        this._onProcessedHandler = null;
        this._lastDetected = null;
        this._confirmMap = {};

        this.state = useState({
            scanning: false,
            scannedCode: null,
            cameraActive: false,
            frameCount: 0,
            detectionCount: 0,
        });

        onMounted(() => {
            console.log("🟢 [SCANNER] Mounted");
            this.initializeScanner();
        });

        onWillUnmount(() => {
            console.log("🔴 [SCANNER] Unmounting");
            this.__destroyed = true;
            this.stopScanner();
        });
    }

    async initializeScanner() {
        if (this.__destroyed) return;

        if (typeof Quagga === 'undefined') {
            console.error("❌ Quagga not loaded");
            this.notification.add("Barcode library not loaded", { type: "danger" });
            return;
        }

        const container = this.scannerContainerRef.el;
        if (!container) {
            console.error("❌ Container not found");
            return;
        }

        console.log("🔵 Container size:", container.offsetWidth, "x", container.offsetHeight);

        // Reset
        this._confirmMap = {};
        this._lastDetected = null;
        this.state.frameCount = 0;
        this.state.detectionCount = 0;

        // ── ORIGINAL SETTINGS that were actually working ──
        // patchSize: "x-large" + halfSample:false = best for long GS1-128 barcodes
        // locate: true = finds barcode at any angle
        const config = {
            inputStream: {
                name: "Live",
                type: "LiveStream",
                target: container,
                constraints: {
                    width: { min: 640, ideal: 1280, max: 1920 },
                    height: { min: 480, ideal: 720, max: 1080 },
                    facingMode: "environment",
                    aspectRatio: { ideal: 16/9 }
                }
            },
            decoder: {
                readers: ["code_128_reader"],
                multiple: false
            },
            locate: true,
            locator: {
                patchSize: "large",  // ← x-large works best for long GS1-128
                halfSample: true       // ← false = full resolution, more accurate
            },
            frequency: 20,
            debug: {
                drawBoundingBox: false,
                showFrequency: false,
                drawScanline: false,
                showPattern: false
            }
        };

        console.log("🔵 Calling Quagga.init...");

        Quagga.init(config, (err) => {
            if (this.__destroyed) return;

            if (err) {
                console.error("❌ Quagga.init failed:", err);
                this.notification.add(`Scanner error: ${err.message}`, { type: "danger" });
                return;
            }

            console.log("✅ Quagga.init SUCCESS");

            // Remove old handlers first
            if (this._onDetectedHandler) {
                Quagga.offDetected(this._onDetectedHandler);
            }
            if (this._onProcessedHandler) {
                Quagga.offProcessed(this._onProcessedHandler);
            }

            // Frame counter - verify camera is processing
            this._onProcessedHandler = () => {
                if (this.__destroyed) return;
                this.state.frameCount++;
                if (this.state.frameCount % 50 === 0) {
                    console.log(`📊 Frames: ${this.state.frameCount} | Detections: ${this.state.detectionCount}`);
                }
            };
            Quagga.onProcessed(this._onProcessedHandler);

            // Detection handler
            this._onDetectedHandler = (result) => this.handleDetected(result);
            Quagga.onDetected(this._onDetectedHandler);

            Quagga.start();
            console.log("✅ Quagga.start() called - scanning active");

            this.state.cameraActive = true;
            this.state.scanning = true;
        });
    }

    handleDetected(result) {
        if (this.__destroyed) return;
        if (!result || !result.codeResult) return;

        this.state.detectionCount++;

        const barcode = result.codeResult.code;
        const format = result.codeResult.format;

        console.log(`📷 Raw: "${barcode}" | Format: ${format}`);

        // Only Code 128
        if (format !== 'code_128') {
            console.warn(`⛔ Wrong format: ${format}`);
            return;
        }

        // Accuracy check
        let accuracy = 0;
        if (result.codeResult.decodedCodes) {
            const codes = result.codeResult.decodedCodes.filter(c => c.error !== undefined);
            if (codes.length > 0) {
                const avgError = codes.reduce((a, b) => a + b.error, 0) / codes.length;
                accuracy = Math.round((1 - avgError) * 100);
            }
        }

        console.log(`🎯 Accuracy: ${accuracy}% | Code: "${barcode}"`);

        if (accuracy < 75) {
            console.warn(`⛔ Low accuracy: ${accuracy}%`);
            return;
        }

        // Clean GS1-128 barcode
        const cleanBarcode = barcode.replace(/[\(\)\s\-]/g, '');
        console.log(`🧹 Clean: "${cleanBarcode}" (length: ${cleanBarcode.length})`);

        if (cleanBarcode.length < 10) {
            console.warn(`⛔ Too short: ${cleanBarcode.length}`);
            return;
        }

        // Skip already processed
        if (this._lastDetected === cleanBarcode) return;

        // Confirm 2 times for accuracy
        this._confirmMap[cleanBarcode] = (this._confirmMap[cleanBarcode] || 0) + 1;
        console.log(`⏳ Confirming: "${cleanBarcode}" ${this._confirmMap[cleanBarcode]}/2`);

        if (this._confirmMap[cleanBarcode] >= 1) {
            console.log(`✅ CONFIRMED: "${cleanBarcode}"`);
            this._confirmMap = {};
            this._lastDetected = cleanBarcode;
            this.handleBarcodeDetected(cleanBarcode);
        }
    }

    stopScanner() {
        if (typeof Quagga !== 'undefined') {
            try {
                if (this._onDetectedHandler) {
                    Quagga.offDetected(this._onDetectedHandler);
                    this._onDetectedHandler = null;
                }
                if (this._onProcessedHandler) {
                    Quagga.offProcessed(this._onProcessedHandler);
                    this._onProcessedHandler = null;
                }
                Quagga.stop();
                console.log("🔴 Quagga stopped");
            } catch (e) {
                console.error("Stop error:", e);
            }
        }
        this.state.cameraActive = false;
        this.state.scanning = false;
    }

    async handleBarcodeDetected(barcode) {
        if (this.__destroyed) return;

        console.log(`🎯 ACCEPTED: "${barcode}"`);
        this.state.scanning = false;
        this.state.scannedCode = barcode;
        this.stopScanner();

//        try {
//            const audio = new Audio('/point_of_sale/static/src/sounds/bell');
//            await audio.play();
//        } catch (e) { /* OK - file not found */ }

        await this.updateWizardBarcode(barcode);
        if (this.__destroyed) return;

        this.notification.add(`✅ Barcode: ${barcode}`, { type: "success" });

        setTimeout(() => {
            if (!this.__destroyed) this.processBarcode();
        }, 800);
    }

    async updateWizardBarcode(barcode) {
        if (this.__destroyed) return;
        const wizardId = this.props.record?.resId;
        console.log(`📝 Wizard id=${wizardId} barcode="${barcode}"`);
        if (wizardId) {
            try {
                await this.orm.write('barcode.scanner.wizard', [wizardId], { barcode });
                if (!this.__destroyed && this.props.record?.load) {
                    await this.props.record.load();
                }
                console.log("✅ Wizard write success");
            } catch (error) {
                if (!this.__destroyed) console.error("❌ Wizard write failed:", error);
            }
        } else {
            console.warn("⚠️ No wizardId found!");
        }
    }

    async processBarcode() {
        if (this.__destroyed) return;
        const wizardId = this.props.record?.resId;
        if (wizardId) {
            try {
                const result = await this.orm.call(
                    'barcode.scanner.wizard',
                    'action_process_barcode',
                    [[wizardId]]
                );
                console.log("✅ Process success:", result);
                if (!this.__destroyed && result) {
                    this.action.doAction(result);
                }
            } catch (error) {
                if (this.__destroyed) return;
                console.error("❌ Process failed:", error.message);
                this.notification.add(error.message || "Package not found", { type: "danger" });
                // Reset and retry scan
                this._lastDetected = null;
                this._confirmMap = {};
                this.initializeScanner();
            }
        }
    }
}

registry.category("view_widgets").add("barcode_scanner_camera", {
    component: BarcodeScannerWidget,
});