"""Regression for actual colors, rather than simply the presence of an image."""
from io import BytesIO
from collections import Counter
import plotly.graph_objects as go
import plotly.express as px
import plotly.io as pio
from PIL import Image
from pypdf import PdfReader
from streamlit.elements.lib.streamlit_plotly_theme import configure_streamlit_plotly_theme
from reports import resolve_pdf_colors, PDF_CATEGORY_COLORS, _plotly_png, make_pdf

def test_benchmark_colors_in_png_and_pdf():
    previous=pio.templates.default
    try:
        configure_streamlit_plotly_theme()
        f=px.bar(x=["A","B"],y=[10,20],color=["first","second"])
        assert f.data[0].marker.color=="#000001"
        g=resolve_pdf_colors(f)
        assert [t.marker.color for t in g.data]==list(PDF_CATEGORY_COLORS[:2])
        assert f.data[0].marker.color=="#000001"
        def check(image):
            counts=Counter(image.convert("RGB").getdata())
            for value in PDF_CATEGORY_COLORS[:2]:
                rgb=tuple(bytes.fromhex(value[1:]))
                assert counts[rgb]>100, (value,counts[rgb])
        check(Image.open(BytesIO(_plotly_png(f.to_json()))))
        pdf=PdfReader(BytesIO(make_pdf("test","Benchmark",{},[],[],[("Benchmark",f)])))
        embedded=[im.image for p in pdf.pages for im in p.images]
        assert embedded
        check(embedded[0])
    finally:
        pio.templates.default=previous

def test_explicit_strategy_colors_and_heatmap_unchanged():
    f=go.Figure(go.Bar(x=[1,2],y=[3,4],marker_color="#315F91"))
    f.add_scatter(x=[1,2],y=[4,5],line=dict(color="#B46F32"))
    g=resolve_pdf_colors(f)
    assert g.data[0].marker.color==f.data[0].marker.color
    assert g.data[1].line.color==f.data[1].line.color
    h=go.Figure(go.Heatmap(z=[[1,2],[3,4]],colorscale="RdBu"))
    assert resolve_pdf_colors(h).data[0].colorscale==h.data[0].colorscale
