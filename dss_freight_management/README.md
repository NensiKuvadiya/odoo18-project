# DSS Freight Management System for Odoo 18

## Overview
Complete Freight and Cargo Management System for Air and Ocean Shipments, developed for DSS International.

## Company Information
**DSS International**  
2495 W 80th St Unit 1A  
Hialeah, FL 33016  
United States

## Features

### Package Management
- ✅ Air Freight Package Registration
- ✅ Ocean Freight Package Registration
- ✅ Package Tracking with Barcode
- ✅ Multiple Package Types (Bag, Box, Pallet, Envelope, Crate)
- ✅ Automatic Weight and Volume Calculations
- ✅ Package Status Tracking (In Warehouse, Shipped, On Hold, Received)
- ✅ Package Label Printing with Barcode

### Shipment Management
- ✅ Air Freight Shipment Manifests
- ✅ Ocean Freight Shipment Manifests
- ✅ Pallet Management
- ✅ Multi-package Shipments
- ✅ Booking and Seal Number Tracking
- ✅ Shipment Manifest Reports

### Dashboard
- ✅ Real-time Statistics
- ✅ Air Warehouse Count
- ✅ Air Shipped Count
- ✅ Ocean Warehouse Count
- ✅ Ocean Shipped Count
- ✅ On Hold Packages Count
- ✅ Total Manifests
- ✅ Total Packages

### Additional Features
- ✅ Consignee Management
- ✅ Carrier Management
- ✅ Supplier Management
- ✅ Email Notifications
- ✅ Barcode Scanning Support
- ✅ Multi-company Support
- ✅ Activity Logging
- ✅ Document Attachments

## Installation

1. Copy the `dss_freight_management` folder to your Odoo addons directory

2. Update the addons list:
   ```bash
   ./odoo-bin -c odoo.conf -u all -d your_database
   ```

3. Go to Apps menu in Odoo

4. Search for "DSS Freight Management System"

5. Click Install

## Configuration

### Initial Setup

1. **Configure Company Information**
   - Go to Settings > Companies
   - Update DSS International company details

2. **Setup Carriers**
   - Go to Freight Management > Configuration > Carriers
   - Add your freight carriers (SWIFTX EXPRESS, etc.)

3. **Setup Consignees**
   - Go to Contacts
   - Create or edit contacts and mark them as Consignees

4. **Setup Suppliers**
   - Go to Contacts
   - Create or edit contacts and mark them as Freight Suppliers

### User Permissions

**Freight User:**
- Can register packages
- Can create shipments
- Can view reports
- Cannot delete records

**Freight Manager:**
- Full access to all freight operations
- Can delete records
- Can configure settings

## Usage

### Registering a Package

1. Go to Freight Management > Register Package
2. Click "New"
3. Fill in package details:
   - Consignee
   - Description
   - Carrier and Supplier
   - Dimensions (Length, Width, Height)
   - Weight
   - Package Type
   - Carrier Type (Air/Ocean)
4. Optionally attach images
5. Check "Send Email" to notify consignee
6. Click Save

### Creating a Shipment

**Method 1: From Package List**
1. Go to Air Warehouse or Ocean Warehouse
2. Select packages to ship
3. Click "Ship Package" button
4. Choose to create new shipment or use existing
5. Optionally assign to pallet
6. Click Submit

**Method 2: Manual Creation**
1. Go to Shipment Manifest
2. Click "New"
3. Fill in shipment details
4. Add packages in Packages tab
5. Click "Confirm Shipment"

### Printing Labels

1. Open a package
2. Click "Print Label" button
3. Label will be generated with:
   - Company information
   - Consignee details
   - Package information
   - Barcode

### Dashboard Usage

1. Go to Freight Management > Dashboard
2. View real-time statistics
3. Click on any card to view filtered packages/shipments

## Technical Details

### Models

**freight.package**
- Main package model
- Tracks all package information
- Generates barcodes automatically
- Computes volumetric weight and dimensions

**freight.shipment**
- Shipment/Manifest model
- Groups packages for shipping
- Tracks booking and seal numbers
- Computes totals

**freight.pallet**
- Pallet management
- Groups packages within a shipment

### Sequences

- Air Freight Packages: PKG48XXX
- Ocean Freight Packages: PKG48XXX
- Air Freight Shipments: Air Freight X
- Ocean Freight Shipments: Ocean Freight X

### Reports

1. **Package Label**
   - 4x6 inch label format
   - Barcode included
   - Company branding

2. **Shipment Manifest**
   - Complete shipment details
   - Package list
   - Totals and statistics

## Dependencies

- base
- stock (Odoo Inventory)
- web
- barcodes
- product
- contacts

## Support

For support and customization requests, please contact:
**DSS International**  
Email: info@dssinternational.com

## Version History

**Version 18.0.1.0.0**
- Initial release for Odoo 18
- Complete freight management system
- Air and Ocean freight support
- Dashboard with statistics
- Package and shipment tracking
- Label and manifest printing

## License

LGPL-3

## Author

DSS International

## Credits

Developed specifically for DSS International's freight management operations.
