# 🛒 Marketplace Connector API Hub – Odoo 19

**Multi-Channel Selling Made Easy: Amazon • Flipkart • Meesho • Etsy • eBay**

Turn Odoo into your central commerce brain that manages multi-channel selling across 5+ marketplaces – all from a single dashboard.

---

## ✅ Supported Marketplaces

| Marketplace  | API                      | Features                                   |
| ------------ | ------------------------ | ------------------------------------------ |
| **Amazon**   | SP-API (Selling Partner) | Orders, Stock, Prices, Listings, LWA OAuth |
| **Flipkart** | Seller API v3            | Orders, Returns, Inventory, Price Updates  |
| **Meesho**   | Partner API              | Orders, Auto-Accept, Stock, Tracking       |
| **Etsy**     | REST API v3              | Receipts, Listings, Inventory, OAuth2      |
| **eBay**     | REST API                 | Fulfillment, Inventory, Tracking, OAuth2   |

---

## 🔥 Core Features

### 📦 Order Sync Engine

- Auto-import orders from all connected marketplaces
- Create Sale Order → Invoice → Delivery in Odoo
- Customer auto-creation with duplicate detection (email/phone)
- SKU-based product resolution (mapping table → default_code → barcode → name)

### 🔗 Product Mapping

- Map Odoo products/variants to marketplace SKUs
- Push product data, images, and attributes
- Per-channel pricing with smart price engine

### 📊 Smart Price Engine

- **Percentage Markup** – e.g. Cost + 15%
- **Fixed Markup** – e.g. Cost + ₹200
- **Fixed Price** – Override with channel-specific price
- **Formula** – Cost × factor + offset
- Min/Max constraints, rounding rules, shipping cost add-on
- Priority-based rule matching (sequence)

### 📈 Stock Sync with Buffer

- Real-time stock push: `Marketplace Stock = Odoo Stock - Buffer`
- Prevents overselling across channels
- Full audit trail (stock before/after per sync)

### 🔔 Webhook Receiver

- Universal endpoint: `/marketplace/webhook/<type>/<account_id>`
- HMAC-SHA256 signature validation
- Auto-process order/stock/return events
- Amazon SNS subscription support

### 📊 Analytics Dashboard (OWL 2)

- Revenue per channel
- Order volume trends (bar chart)
- Top products
- Recent errors panel
- Period filter (7/30/90 days)
- Click-through to records

### ⏰ Scheduled Sync (Cron Jobs)

| Job         | Default Interval         |
| ----------- | ------------------------ |
| Order Sync  | Every 15 minutes         |
| Stock Sync  | Every 30 minutes         |
| Price Sync  | Every 60 minutes         |
| Log Cleanup | Daily (removes >60 days) |

---

## 🏗️ Architecture

```
odoo_marketplace_connector/
├── __manifest__.py
├── __init__.py
├── models/
│   ├── marketplace_account.py    # Multi-marketplace accounts
│   ├── marketplace_product.py    # Product mapping (Odoo ↔ Marketplace)
│   ├── marketplace_order.py      # Order import + SO creation
│   ├── marketplace_log.py        # Audit log + dashboard data
│   ├── price_rule.py             # Smart pricing engine
│   └── stock_sync.py             # Stock sync history
├── controllers/
│   └── webhook_controller.py     # Webhook receiver
├── services/
│   ├── base_service.py           # Abstract base (HTTP, auth, logging)
│   ├── amazon_service.py         # Amazon SP-API adapter
│   ├── flipkart_service.py       # Flipkart Seller API adapter
│   ├── meesho_service.py         # Meesho Partner API adapter
│   ├── etsy_service.py           # Etsy REST API adapter
│   └── ebay_service.py           # eBay REST API adapter
├── views/                        # Form/List/Kanban/Search views
├── data/                         # Cron jobs + default price rules
├── security/                     # Access control (ir.model.access.csv)
└── static/src/                   # OWL dashboard (JS/XML/SCSS)
```

### Service Abstraction Pattern

```
BaseMarketplaceService (abstract)
├── AmazonService
├── FlipkartService
├── MeeshoService
├── EtsyService
└── EbayService
```

Factory function: `get_service(account)` → returns the right adapter.

---

## ⚙️ Installation

1. Copy `odoo_marketplace_connector` to your addons path
2. Install the `requests` Python package: `pip install requests`
3. Restart Odoo and update the apps list
4. Install "Marketplace Connector API Hub" from the Apps menu

### Dependencies

- Odoo 19 modules: `base`, `web`, `sale_management`, `sale_stock`, `product`, `stock`, `contacts`, `account`
- Python: `requests`

---

## 🚀 Quick Start

1. **Add Account** → Marketplace → Configuration → Accounts
2. Enter API credentials (Key, Secret, Seller ID)
3. Click **Test Connection**
4. Set warehouse, buffer stock, auto-sync options
5. Map products in **Product Mappings**
6. Configure **Price Rules** per channel
7. Watch orders flow in via **Dashboard**

---

## 🔐 Security

- API credentials stored encrypted in Odoo
- Webhook signature validation (HMAC-SHA256)
- Role-based access: System users get full CRUD; regular users get read-only on accounts/logs
- Multi-company support

---

## 📝 License

**LGPL-3** (Odoo Proprietary License v1.0)

---

## 👨‍💻 Author

**Aura Odoo Tech**

- Website: [auraodoo.tech](https://www.auraodoo.tech/)
- Price: $499 USD
