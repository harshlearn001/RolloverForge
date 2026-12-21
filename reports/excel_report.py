from pathlib import Path
import pandas as pd
def create_report(stock_df,index_df,path:Path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with pd.ExcelWriter(path,engine="openpyxl") as w:
        stock_df.to_excel(w,sheet_name="Equity Rollover",index=False)
        index_df.to_excel(w,sheet_name="Index Rollover",index=False)
        for ws in w.book.worksheets:
            ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width=min(max(len(str(c.value or "")) for c in col)+2,28)
    return path
