# -*- coding: utf-8 -*-
"""
Marketplace Service Factory.
Returns the correct service instance for a given marketplace account.
"""

from .base_service import BaseMarketplaceService
from .amazon_service import AmazonService
from .flipkart_service import FlipkartService
from .meesho_service import MeeshoService
from .etsy_service import EtsyService
from .ebay_service import EbayService


_SERVICE_MAP = {
    'amazon': AmazonService,
    'flipkart': FlipkartService,
    'meesho': MeeshoService,
    'etsy': EtsyService,
    'ebay': EbayService,
}


def get_service(account):
    """
    Factory function: return the correct service class instance for the account.

    :param account: marketplace.account record
    :returns: BaseMarketplaceService subclass instance
    """
    cls = _SERVICE_MAP.get(account.marketplace_type)
    if not cls:
        raise ValueError(f"Unsupported marketplace type: {account.marketplace_type}")
    return cls(account)
