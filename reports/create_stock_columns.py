# TGT and RANK formulas have not yet been confirmed; these columns remain NA.
import pandas as pd
def create_stock_columns(df):
    out=df.copy()
    for c in ["M_O_M","BASIS","TGT.","ROLLOVER","AVG_ROLL","ROLLOVER_COST","AVG_COST","RANK","DIFF","PREVIOUS_ROLLOVER","PREVIOUS_COST"]:
        if c not in out: out[c]=pd.NA
    return out
