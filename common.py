from datetime import datetime
from pathlib import Path
import logging
def parse_date(s):
    for f in ("%d-%m-%Y","%d/%m/%Y","%Y-%m-%d"):
        try: return datetime.strptime(s.strip(),f).date()
        except ValueError: pass
    raise ValueError("Enter date as DD-MM-YYYY.")
def month_of(d): return d.strftime("%Y-%m")
def logger_for(folder,month):
    folder.mkdir(parents=True,exist_ok=True)
    log=logging.getLogger("RolloverForge"); log.setLevel(logging.INFO); log.handlers.clear()
    fmt=logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for h in (logging.FileHandler(folder/f"rolloverforge_{month}.log",encoding="utf-8"),logging.StreamHandler()):
        h.setFormatter(fmt); log.addHandler(h)
    return log
