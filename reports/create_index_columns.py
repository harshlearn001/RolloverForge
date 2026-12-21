# Support/resistance and rollover definitions must be approved before calculation.
import pandas as pd
def create_index_columns(df):
    out=df.copy()
    for c in ["M_O_M","BASIS","SUPPORT","RESISTANCE","ROLLOVER","AVG_ROLL","ROLLOVER_COST","AVG_COST","DIFF","PREVIOUS_ROLLOVER","PREVIOUS_COST"]:
        if c not in out: out[c]=pd.NA
    return out
