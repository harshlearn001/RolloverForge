import pandas as pd
from config.paths import CLEAN,MASTER
from common import month_of
from master.master_utils import upsert
def master_cm(expiry_date):
    m=month_of(expiry_date); df=pd.read_parquet(CLEAN/m/"CM"/"equity_spot.parquet")
    return upsert(df,MASTER/"CM"/"spot_master.parquet",["TRADE_DATE","SYMBOL"])
