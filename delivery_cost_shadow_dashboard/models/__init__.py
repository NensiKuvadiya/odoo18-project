from . import delivery_cost_temp
from . import stock_picking
from . import account_move
from . import project_project        # main override: injects temp costs + strips materials
from . import sale_order
from . import project_project_timesheet  # bridge: final MRO guarantee — always strips materials last
