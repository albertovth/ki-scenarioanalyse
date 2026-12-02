"""Local, paginated reports. Accept already-computed result tables; no model calls."""
from io import BytesIO
from xml.sax.saxutils import escape
import numbers, copy, hashlib
from functools import lru_cache
from report_view import ReportView
from model import active_count
from pypdf import PdfReader, PdfWriter
from reportlab.platypus import KeepTogether, Image, PageBreak
from reportlab.pdfbase.pdfmetrics import stringWidth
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

def make_pdf(scenario_id, module, assumptions, sections, caveats, figures=()):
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
           para("Appversjon: "+APP_VERSION+" | Dataversjon (SHA-256): "+DATA_VERSION)]
    if assumptions: story.append(para("Forutsetninger",styles["Heading2"]))
    for k,v in assumptions.items(): story.append(para(str(k)+": "+format_value(v)))
    # Figures are the exact Plotly objects captured by the screen renderer.
    for title,figure in figures:
        picture=figure_image(figure,doc.width,doc.height-70)
        story.append(KeepTogether([para(title,styles["Heading2"]),picture,Spacer(1,9)]))
    for title,data in sections:
        if isinstance(data,pd.DataFrame):
            rows=[list(data.columns)]+data.astype(object).where(pd.notna(data),None).values.tolist()
        else: rows=data
        if not rows or len(rows)==1:
            story.append(KeepTogether([para(title,styles["Heading2"]),para("Ingen resultater for de valgte innstillingene.")]))
            continue
        n=len(rows[0])
        access=any(isinstance(c,dict) for r in rows for c in r)
        chunk=3 if access else 5
        panels=[[0]+list(range(start,min(start+chunk,n))) for start in range(1,n,chunk)] or [[0]]
        for panel_i,ix in enumerate(panels):
            heading=title+(f" – kolonnegruppe {panel_i+1} av {len(panels)}" if len(panels)>1 else "")
            # Put the title inside a repeated header row: a split cannot orphan it.
            table_rows_title=para(heading,styles["Heading2"])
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
            table_rows.insert(0,[table_rows_title]+[""]*(len(ix)-1))
            table=LongTable(table_rows,colWidths=widths,repeatRows=2,splitByRow=1,splitInRow=1,hAlign="LEFT")
            commands=[(c,(x,y+1),(xx,yy+1),v) for c,(x,y),(xx,yy),v in commands]
            table.setStyle(TableStyle([("SPAN",(0,0),(-1,0)),("BACKGROUND",(0,0),(-1,0),colors.white),("BACKGROUND",(0,1),(-1,1),colors.HexColor("#28465A")),
                 ("VALIGN",(0,0),(-1,-1),"TOP"),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#D1D7DC")),
                 ("ROWBACKGROUNDS",(0,2),(-1,-1),[colors.white,colors.HexColor("#F3F6F8")]),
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

def report_chart(st,title,figure,**kwargs):
    """Capture without changing the interactive figure."""
    st.session_state.setdefault("_report_figures",[]).append((title,copy.deepcopy(figure)))
    return st.plotly_chart(figure,**kwargs)

# Streamlit's browser replaces reserved near-black categorical colors with
# theme colors. Kaleido has no Streamlit frontend, so resolve those placeholders
# to the built-in light-theme palette for the white PDF page.
# Source: Streamlit streamlit_plotly_theme.py and defaultCategoricalColorsArray.
PDF_CATEGORY_COLORS = ("#0068c9","#83c9ff","#ff2b2b","#ffabab","#29b09d",
                       "#7defa1","#ff8700","#ffd16a","#6d3fc0","#d5dae5")
_PDF_COLOR_MAP = {f"#{i:06d}":color for i,color in enumerate(PDF_CATEGORY_COLORS,1)}

def resolve_pdf_colors(figure):
    """Copy a figure, resolving only color placeholders, never its data."""
    import plotly.graph_objects as go
    def colors(value):
        if isinstance(value,str):
            return _PDF_COLOR_MAP.get(value.lower(),value)
        if isinstance(value,(list,tuple)):
            return [colors(v) for v in value]
        return value
    def walk(value):
        if isinstance(value,dict):
            return {k:colors(v) if k in ("color","colorway","colors","colorscale","fillcolor","linecolor") else walk(v)
                    for k,v in value.items()}
        if isinstance(value,(list,tuple)):
            return [walk(v) for v in value]
        return value
    return go.Figure(walk(figure.to_plotly_json()))

@lru_cache(maxsize=32)
def _plotly_png(spec):
    import plotly.io as pio
    fig=resolve_pdf_colors(pio.from_json(spec))
    height=max(440,min(900,int(fig.layout.height or 540)))
    # Static export uses a white page and enough room for tick labels/legends.
    # Trace data, axis ranges, colors and legend entries are unchanged.
    fig.update_layout(paper_bgcolor="white",plot_bgcolor="white",font=dict(color="#17212B"),
                      width=1100,height=height,autosize=False)
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    return pio.to_image(fig,format="png",scale=2)

def figure_image(figure,max_width,max_height):
    # High-resolution static image (not an approximation or regenerated chart).
    from reportlab.lib.utils import ImageReader
    blob=_plotly_png(figure.to_json())
    w,h=ImageReader(BytesIO(blob)).getSize()
    scale=min(max_width/w,max_height/h)
    return Image(BytesIO(blob),width=w*scale,height=h*scale)

def report_download(st,module, assumptions, sections, caveats):
    figures=list(st.session_state.get("_report_figures",[]))
    if isinstance(st,ReportView):
        st.reports.append((module,assumptions,sections,caveats,figures))
        return
    # Generate only on explicit request; the table-only report is not substituted
    # when a chart renderer fails. Keep the last generated report for tests.
    import json
    digest=hashlib.sha256()
    digest.update(str((st.session_state["scenario_id"],module,assumptions,caveats)).encode())
    for title,table in sections:
        digest.update(title.encode())
        digest.update((table.to_json(orient="split",default_handler=str) if isinstance(table,pd.DataFrame) else json.dumps(table,ensure_ascii=False,default=str)).encode())
    for title,fig in figures:
        digest.update(title.encode()); digest.update(fig.to_json().encode())
    key=digest.hexdigest()
    if st.session_state.get("_module_pdf_key")!=key:
        st.session_state.pop("_last_pdf",None)
        st.session_state.pop("_module_pdf_key",None)
    if st.button("Klargjør modulrapport (PDF)",key="prepare_module"):
        try:
            with st.spinner("Eksporterer diagrammer …"):
                st.session_state["_last_pdf"]=make_pdf(st.session_state["scenario_id"],module,assumptions,sections,caveats,figures)
            st.session_state["_module_pdf_key"]=key
        except Exception as e: st.error("Kunne ikke generere modulrapport: "+str(e))
    if st.session_state.get("_module_pdf_key")==key:
        st.download_button("Last ned modulrapport (PDF)",st.session_state["_last_pdf"],
                           file_name="modulrapport.pdf",mime="application/pdf",key="module_report_pdf")

def combined_pdf(doc,chapters):
    """Cover/contents followed by exact module reports, all in a single file."""
    rendered=[make_pdf(doc["scenario_id"],*chapter) for chapter in chapters]
    readers=[PdfReader(BytesIO(data)) for data in rendered]
    cfg=doc["inputs"]["cost"]["config"]
    buf=BytesIO()
    cover=SimpleDocTemplate(buf,pagesize=landscape(A4),leftMargin=50,rightMargin=50,topMargin=55,bottomMargin=45,
                            title="Samlet scenariorapport")
    styles=getSampleStyleSheet()
    def p(text,style="Normal"): return Paragraph(escape(str(text)),styles[style])
    story=[p("Samlet scenariorapport","Title"),Spacer(1,20),p("Scenario-ID: "+doc["scenario_id"],"Heading2"),
        p("Appversjon: "+APP_VERSION),p("Dataversjon: "+DATA_VERSION),Spacer(1,16),
        p("Behovsprofil: "+doc["inputs"]["benchmark"]["preset"]),
        p(f"Ansatte: {cfg['workforce']}  |  Månedlig aktive: {active_count(cfg)}"),
        p("Begge kostnadsvisninger inngår med samme scenarioforutsetninger."),Spacer(1,22),p("Innhold","Heading2")]
    page=2
    for chapter,reader in zip(chapters,readers):
        story.append(p(f"{chapter[0]} – side {page}"))
        page+=len(reader.pages)
    cover.build(story)
    writer=PdfWriter()
    cover_reader=PdfReader(BytesIO(buf.getvalue()))
    if len(cover_reader.pages)!=1: raise ValueError("Forsiden fikk uventet flere sider.")
    writer.append(cover_reader)
    for chapter,reader in zip(chapters,readers):
        writer.append(reader,outline_item=chapter[0])
    # Global page numbering supplements the module-local footers.
    from reportlab.pdfgen import canvas
    for i,page in enumerate(writer.pages,1):
        overlay=BytesIO(); w=float(page.mediabox.width); h=float(page.mediabox.height)
        c=canvas.Canvas(overlay,pagesize=(w,h)); c.setFont("Helvetica",8)
        c.drawCentredString(w/2,22,f"Samlet rapport – side {i} av {len(writer.pages)}"); c.save()
        page.merge_page(PdfReader(BytesIO(overlay.getvalue())).pages[0])
    writer.add_metadata({"/Title":"Samlet scenariorapport","/Subject":doc["scenario_id"]})
    out=BytesIO(); writer.write(out); return out.getvalue()
