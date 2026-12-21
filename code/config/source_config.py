API = "https://www.nseindia.com/api/reports"
HOME = "https://www.nseindia.com/"

ARCHIVES = {
    "FO": {
        "name": "F&O-Market Activity Report (zip)",
        "type": "daily-reports",
        "category": "derivatives",
        "section": "derivatives",
    },
    "PR": {
        "name": "CM - Bhavcopy (PR.zip)",
        "type": "daily-reports",
        "category": "capital-market",
        "section": "equities",
    },
}

CM_URL = (
    "https://nsearchives.nseindia.com/content/cm/"
    "BhavCopy_NSE_CM_0_0_0_{ymd}_F_0000.csv.zip"
)

INDEX_MAP = {
    "Nifty 50": "NIFTY",
    "Nifty Bank": "BANKNIFTY",
    "Nifty Fin Service": "FINNIFTY",
    "NIFTY MID SELECT": "MIDCPNIFTY",
    "Nifty Next 50": "NIFTYNXT50",
    "Nifty FPI 150": "NIFTYFPI",
}
