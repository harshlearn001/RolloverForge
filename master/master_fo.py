import pandas as pd
from config.paths import CLEAN,MASTER
from common import month_of
from master.master_utils import upsert
def master_fo(expiry_date):
    m=month_of(expiry_date); df=pd.read_parquet(CLEAN/m/"FO"/"futures.parquet")
    # TRADE_DATE should be sourced from validated archive identity in later integration.
    df["TRADE_DATE"]=pd.Timestamp(expiry_date)
    return upsert(df,MASTER/"FO"/"futures_master.parquet",["TRADE_DATE","INSTRUMENT","SYMBOL","EXP_DATE"])
