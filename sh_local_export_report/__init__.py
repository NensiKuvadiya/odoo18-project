# -*- coding: utf-8 -*-
# Part of Softhealer Technologies.

from . import models

import qrcode
import base64
from io import BytesIO

import logging

_logger = logging.getLogger(__name__)


def _create_web_qr_code(env):
    companies = env['res.company'].search([])
    for comapny in companies:
        website = comapny.website
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data(website)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        img_str = base64.b64encode(buffer.getvalue()).decode()
        comapny.sh_web_qr = img_str