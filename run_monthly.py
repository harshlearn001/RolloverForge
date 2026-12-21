import sys
from common import parse_date,month_of,logger_for
from config.paths import ensure_dirs,LOGS
from download.download_fo import download_fo
from download.download_cm import download_cm
from download.download_pr import download_pr
from extract.extract_fo import extract_fo
from extract.extract_cm import extract_cm
from extract.extract_pr import extract_pr
from clean.clean_fo import clean_fo
from clean.clean_cm import clean_cm
from clean.clean_pr import clean_pr
def main():
    ensure_dirs()
    print("="*54+"\\n ROLLOVERFORGE - MONTHLY NSE DATA PIPELINE\\n"+"="*54)
    d=parse_date(input("Enter actual monthly expiry trading date (DD-MM-YYYY): "))
    m=month_of(d); log=logger_for(LOGS,m)
    log.warning("Input date is treated as the actual NSE expiry trading session; verify holiday adjustment.")
    try:
        for name,fn in [("FO Market Activity",download_fo),("CM UDiFF Bhavcopy",download_cm),("PR Index Archive",download_pr)]:
            log.info("DOWNLOAD: %s",name); log.info("Saved: %s",fn(d,d))
        for name,fn in [("FO",extract_fo),("CM",extract_cm),("PR",extract_pr)]:
            log.info("EXTRACT: %s",name); log.info("Files: %s",len(fn(d)))
        for name,fn in [("FO",clean_fo),("CM",clean_cm),("PR",clean_pr)]:
            log.info("CLEAN: %s",name); log.info("Outputs: %s",fn(d))
        log.info("Download, extraction and cleaning completed.")
        log.info("Master updates/report generation are not run automatically in this initial build.")
    except Exception:
        log.exception("PIPELINE FAILED; later stages stopped."); sys.exit(1)
if __name__=="__main__": main()
