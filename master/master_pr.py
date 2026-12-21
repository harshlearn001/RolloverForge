from config.paths import CLEAN,MASTER
from common import month_of
from master.master_utils import upsert
def master_pr(expiry_date):
    m=month_of(expiry_date); df=__import__("pandas").read_parquet(CLEAN/m/"PR"/"index_spot.parquet")
    return upsert(df,MASTER/"PR"/"index_master.parquet",["TRADE_DATE","SYMBOL"])
