from pathlib import Path
import shutil
import pandas as pd
from config.settings import ALLOW_MASTER_UPDATE
def upsert(df,path,keys):
    if not ALLOW_MASTER_UPDATE: raise RuntimeError("Master updates disabled. Enable only after explicit approval.")
    path.parent.mkdir(parents=True,exist_ok=True); backup=path.parent/"backups"; backup.mkdir(exist_ok=True)
    if path.exists():
        shutil.copy2(path,backup/f"{path.stem}_backup{path.suffix}")
        old=pd.read_parquet(path); df=pd.concat([old,df],ignore_index=True)
    missing=[k for k in keys if k not in df]
    if missing: raise ValueError(f"Missing master keys: {missing}")
    df=df.drop_duplicates(keys,keep="last").sort_values(keys)
    tmp=path.with_name(path.stem+".tmp"+path.suffix); df.to_parquet(tmp,index=False)
    pd.read_parquet(tmp); tmp.replace(path); return path
