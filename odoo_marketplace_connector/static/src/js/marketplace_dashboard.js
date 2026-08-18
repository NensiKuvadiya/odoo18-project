/** @odoo-module **/
import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class MarketplaceDashboard extends Component {
      static template = "odoo_marketplace_connector.MarketplaceDashboard";
      static props = ["*"];

      setup() {
            this.orm = useService("orm");
            this.actionService = useService("action");
            this.notification = useService("notification");

            this.state = useState({
                  loading: true,
                  channels: [],
                  dailyOrders: [],
                  topProducts: [],
                  recentErrors: [],
                  totals: {
                        total_revenue: 0,
                        total_orders: 0,
                        total_products: 0,
                        total_errors: 0,
                  },
                  period: "7",
            });

            onWillStart(async () => {
                  await this.loadDashboardData();
            });
      }

      async loadDashboardData() {
            this.state.loading = true;
            try {
                  const data = await this.orm.call(
                        "marketplace.log",
                        "get_dashboard_data",
                        [],
                        { days: parseInt(this.state.period) }
                  );
                  this.state.channels = data.channels || [];
                  this.state.dailyOrders = data.daily_orders || [];
                  this.state.topProducts = data.top_products || [];
                  this.state.recentErrors = data.recent_errors || [];

                  // Calculate totals
                  let totalRevenue = 0, totalOrders = 0, totalProducts = 0;
                  for (const ch of this.state.channels) {
                        totalRevenue += ch.revenue || 0;
                        totalOrders += ch.order_count || 0;
                        totalProducts += ch.product_count || 0;
                  }
                  this.state.totals = {
                        total_revenue: totalRevenue,
                        total_orders: totalOrders,
                        total_products: totalProducts,
                        total_errors: this.state.recentErrors.length,
                  };
            } catch (e) {
                  this.notification.add(_t("Failed to load dashboard data"), {
                        type: "danger",
                  });
                  console.error(e);
            }
            this.state.loading = false;
      }

      async onPeriodChange(ev) {
            this.state.period = ev.target.value;
            await this.loadDashboardData();
      }

      formatCurrency(value) {
            return new Intl.NumberFormat("en-IN", {
                  style: "currency",
                  currency: "INR",
                  minimumFractionDigits: 0,
                  maximumFractionDigits: 0,
            }).format(value || 0);
      }

      getChannelIcon(type) {
            const icons = {
                  amazon: "fa-amazon",
                  flipkart: "fa-shopping-bag",
                  meesho: "fa-mobile",
                  etsy: "fa-etsy",
                  ebay: "fa-shopping-cart",
            };
            return icons[type] || "fa-globe";
      }

      getChannelColor(type) {
            const colors = {
                  amazon: "#FF9900",
                  flipkart: "#2874F0",
                  meesho: "#570A57",
                  etsy: "#F1641E",
                  ebay: "#E53238",
            };
            return colors[type] || "#875A7B";
      }

      onViewOrders() {
            this.actionService.doAction("odoo_marketplace_connector.marketplace_order_action");
      }

      onViewProducts() {
            this.actionService.doAction("odoo_marketplace_connector.marketplace_product_action");
      }

      onViewAccounts() {
            this.actionService.doAction("odoo_marketplace_connector.marketplace_account_action");
      }

      onViewLogs() {
            this.actionService.doAction("odoo_marketplace_connector.marketplace_log_action");
      }

      onViewChannelOrders(channelType) {
            this.actionService.doAction({
                  type: "ir.actions.act_window",
                  name: _t("Orders - " + channelType),
                  res_model: "marketplace.order",
                  view_mode: "list,form",
                  domain: [["account_id.marketplace_type", "=", channelType]],
            });
      }
}

registry.category("actions").add("marketplace_dashboard", MarketplaceDashboard);
