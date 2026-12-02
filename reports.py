"""Local, paginated reports. Accept already-computed result tables; no model calls."""
from io import BytesIO
from xml.sax.saxutils import escape
import numbers
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle
from scenario_io import APP_VERSION, DATA_VERSION

def format_value(value):
    if value is None or (isinstance(value,numbers.Real) and pd.isna(value)):
        return "–"
    if isinstance(value,bool): return "Ja" if value else "Nei"
    if isinstance(value,numbers.Integral): return str(value)
    if isinstance(value,numbers.Real): return f"{value:.2f}"
    return str(value)

def make_pdf(scenario_id, module, assumptions, sections, caveats):
    """sections: iterable of (title, DataFrame or list of cell rows).
    Access cells may have text and fill keys. Split wide tables horizontally,
    repeating the first column and header, without dropping any results.
    """
    buf=BytesIO()
    doc=SimpleDocTemplate(buf,pagesize=landscape(A4),leftMargin=34,rightMargin=34,
                          topMargin=34,bottomMargin=42,title=module,author="KI-scenarioanalyse")
    styles=getSampleStyleSheet()
    cell_style=ParagraphStyle("Cell",fontName="Helvetica",fontSize=8.5,leading=11,
                              splitLongWords=True,spaceAfter=0)
    header_style=ParagraphStyle("Header",parent=cell_style,fontName="Helvetica-Bold",textColor=colors.white)
    body=ParagraphStyle("Body",parent=styles["BodyText"],fontSize=10,leading=14,spaceAfter=5)
    def para(v,style=body):
        return Paragraph(escape(format_value(v)).replace("\n","<br/>"),style)
    story=[para(module,styles["Title"]),para("Scenario-ID: "+str(scenario_id)),
           para("Appversjon: "+APP_VERSION+" | Dataversjon (SHA-256): "+DATA_VERSION),
           para("Forutsetninger",styles["Heading2"])]
    for k,v in assumptions.items(): story.append(para(str(k)+": "+format_value(v)))
    for title,data in sections:
        story.append(para(title,styles["Heading2"]))
        if isinstance(data,pd.DataFrame):
            rows=[list(data.columns)]+data.astype(object).where(pd.notna(data),None).values.tolist()
        else: rows=data
        if not rows or len(rows)==1:
            story.append(para("Ingen resultater for de valgte innstillingene."))
            continue
        n=len(rows[0])
        access=any(isinstance(c,dict) for r in rows for c in r)
        chunk=3 if access else 5
        panels=[[0]+list(range(start,min(start+chunk,n))) for start in range(1,n,chunk)] or [[0]]
        for panel_i,ix in enumerate(panels):
            if len(panels)>1: story.append(para(f"Kolonnegruppe {panel_i+1} av {len(panels)}"))
            table_rows=[]; commands=[]
            for y,row in enumerate(rows):
                rendered=[]
                for x,j in enumerate(ix):
                    v=row[j]
                    if isinstance(v,dict):
                        s=v.get("text","")
                        if y and v.get("status"): s += "\n"+v["status"]
                        fill=v.get("fill")
                        if y and fill in ("D8EAD6","FFF1BF","FAD9BB","F2CDCD","E5E5E5"):
                            commands.append(("BACKGROUND",(x,y),(x,y),colors.HexColor("#"+fill)))
                        v=s
                    rendered.append(para(v,header_style if y==0 else cell_style))
                table_rows.append(rendered)
            first=doc.width*(.30 if access else .27) if len(ix)>1 else doc.width
            widths=[first]+[(doc.width-first)/(len(ix)-1)]*(len(ix)-1) if len(ix)>1 else [first]
            table=LongTable(table_rows,colWidths=widths,repeatRows=1,splitByRow=1,splitInRow=1,hAlign="LEFT")
            table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#28465A")),
                 ("VALIGN",(0,0),(-1,-1),"TOP"),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#D1D7DC")),
                 ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F3F6F8")]),
                 ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),*commands]))
            story.extend([table,Spacer(1,9)])
    story.append(para("Forbehold",styles["Heading2"]))
    for item in caveats: story.append(para(item))
    def footer(canvas,document):
        canvas.setFont("Helvetica",8); canvas.setFillColor(colors.HexColor("#53616A"))
        canvas.drawString(34,22,"KI-scenarioanalyse  |  "+str(scenario_id)[:80])
        canvas.drawRightString(landscape(A4)[0]-34,22,f"Side {document.page}")
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return buf.getvalue()

def report_download(module, assumptions, sections, caveats):
    import streamlit as st
    data=make_pdf(st.session_state["scenario_id"],module,assumptions,sections,caveats)
    # The bytes are retained for a round-trip test and browser download, not persisted.
    st.session_state["_last_pdf"]=data
    st.download_button("Last ned modulrapport (PDF)",data,
                       file_name="modulrapport.pdf",mime="application/pdf",key="module_report_pdf")
