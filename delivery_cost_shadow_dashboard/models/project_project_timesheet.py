from odoo import models
import logging

_logger = logging.getLogger(__name__)


class ProjectProjectMaterialsBridge(models.Model):
    """
    Final MRO layer — must be last in __init__.py.
    """
    _inherit = 'project.project'

    def _get_profitability_items(self, with_action=True):
        profitability = super()._get_profitability_items(with_action)
        # _strip_materials is already called in project_project
        return profitability