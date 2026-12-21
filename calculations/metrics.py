import pandas as pd
def basis(future_close,spot_close):
    if pd.isna(future_close) or pd.isna(spot_close): return pd.NA
    return future_close-spot_close
def mom(current,previous):
    if pd.isna(current) or pd.isna(previous) or previous==0: return pd.NA
    return (current-previous)/previous*100
def rollover_cost(current_future,next_future):
    if pd.isna(current_future) or pd.isna(next_future) or current_future==0: return pd.NA
    return (next_future-current_future)/current_future*100
def rollover_oi(current_oi,next_oi):
    total=current_oi+next_oi
    if pd.isna(current_oi) or pd.isna(next_oi) or total==0: return pd.NA
    return next_oi/total*100
def average_previous_six(values):
    s=pd.to_numeric(pd.Series(values),errors="coerce").dropna().tail(6)
    return s.mean() if len(s) else pd.NA
