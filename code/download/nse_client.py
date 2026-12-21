import json,time,zipfile
from pathlib import Path
from urllib.parse import urlencode
import requests
from config.settings import TIMEOUT,RETRIES,RETRY_DELAY,USER_AGENT
from config.source_config import API,HOME
class NSEClient:
 def __init__(self):
    self.s=requests.Session()
    self.s.headers.update({"User-Agent":USER_AGENT,"Referer":HOME,"Accept":"*/*","Origin":"https://www.nseindia.com"})
    self.s.get(HOME,timeout=TIMEOUT)
 def fetch(self,url,dest):
    dest=Path(dest); dest.parent.mkdir(parents=True,exist_ok=True); err=None
    for n in range(RETRIES):
     try:
      r=self.s.get(url,timeout=TIMEOUT,stream=True); r.raise_for_status()
      tmp=dest.with_suffix(dest.suffix+".part")
      with tmp.open("wb") as f:
       for chunk in r.iter_content(262144):
        if chunk: f.write(chunk)
      with tmp.open("rb") as f: sig=f.read(4)
      if sig[:2]!=b"PK": raise ValueError(f"Not a ZIP archive; response starts {sig!r}. NSE endpoint/selector may need updating.")
      with zipfile.ZipFile(tmp) as z:
       bad=z.testzip()
       if bad: raise ValueError(f"Corrupt ZIP member: {bad}")
      tmp.replace(dest); return dest
     except Exception as e:
      err=e
      if n<RETRIES-1: time.sleep(RETRY_DELAY*(n+1))
    raise RuntimeError(f"Download failed after {RETRIES} attempts: {err}")
 def report(self,spec,d,kind,dest):
    params={"archives":json.dumps([spec],separators=(",",":")),"date":d.strftime("%d-%b-%Y"),"type":kind,"mode":"single"}
    return self.fetch(API+"?"+urlencode(params),dest)
