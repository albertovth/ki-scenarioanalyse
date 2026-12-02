"""Read-only presentation adapter used to render the existing module code for PDF.

No Streamlit testing API, global monkeypatch, subprocess or live session is used.
A separate state dictionary is populated from a validated scenario for every
chapter. Widget methods return committed values/defaults; actions cannot fire.
"""
from copy import deepcopy

class ReportStop(Exception):
    """Normal early stop of a module, e.g. no qualifying alternative."""

class State(dict):
    def __getattr__(self, key):
        try: return self[key]
        except KeyError as exc: raise AttributeError(key) from exc
    def __setattr__(self,key,value): self[key]=value

class ColumnConfig:
    def NumberColumn(self,*args,**kwargs): return None
    def SelectboxColumn(self,*args,**kwargs): return None

class ReportView:
    def __init__(self):
        self.session_state=State()
        self.sidebar=self
        self.column_config=ColumnConfig()
        self.reports=[]
        self.warnings=[]
    def __enter__(self): return self
    def __exit__(self,*exc): return False
    def _noop(self,*args,**kwargs): return None
    set_page_config=caption=info=subheader=write=dataframe=markdown=latex=title=header=metric=table=plotly_chart=download_button=_noop
    def warning(self,message,*args,**kwargs): self.warnings.append(str(message))
    def error(self,message,*args,**kwargs): self.warnings.append(str(message))
    def container(self,*args,**kwargs): return self
    form=expander=container
    def columns(self,spec,*args,**kwargs):
        return [self for _ in range(spec if isinstance(spec,int) else len(spec))]
    def _value(self,key,default):
        if key is None: return deepcopy(default)
        if key not in self.session_state: self.session_state[key]=deepcopy(default)
        return self.session_state[key]
    def selectbox(self,label,options,index=0,key=None,**kwargs):
        options=list(options)
        default=options[index] if options and index is not None else None
        value=self._value(key,default)
        if value not in options:
            # A detail selector may become invalid after quality filtering.
            if key is not None: self.session_state[key]=default
            return default
        return value
    radio=selectbox
    def multiselect(self,label,options,default=None,key=None,**kwargs):
        options=list(options)
        value=self._value(key,[] if default is None else list(default))
        return [v for v in value if v in options]
    def slider(self,label,min_value=None,max_value=None,value=None,step=None,key=None,**kwargs):
        return self._value(key,min_value if value is None else value)
    def number_input(self,label,min_value=None,max_value=None,value=None,step=None,key=None,**kwargs):
        return self._value(key,min_value if value is None else value)
    def checkbox(self,label,value=False,key=None,**kwargs): return self._value(key,value)
    def text_input(self,label,value="",key=None,**kwargs): return self._value(key,value)
    def data_editor(self,data,*args,**kwargs): return data.copy(deep=True)
    def button(self,*args,**kwargs): return False
    form_submit_button=button
    def file_uploader(self,*args,**kwargs): return None
    def stop(self): raise ReportStop()
    def rerun(self): raise RuntimeError("En rapportvisning kan ikke starte en interaktiv omkjøring.")
