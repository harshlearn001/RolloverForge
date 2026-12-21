import pandas as pd
from calculations.metrics import basis,mom,rollover_cost
def test_basis(): assert basis(101,100)==1
def test_mom(): assert mom(110,100)==10
def test_roll_cost(): assert rollover_cost(100,102)==2
def test_missing(): assert pd.isna(rollover_cost(100,pd.NA))
