from __future__ import annotations
from .model import Token, Span
from .profiles import LanguageProfile

_MULTI_OPS=("<<=",">>=","::","->","=>","??","?.","!!","&&","||","==","!=","<=",">=","++","--","+=","-=","*=","/=","%=","<<",">>","..","...","&mut")

def lex(source: str, profile: LanguageProfile) -> list[Token]:
    out=[]; i=0; line=1; col=1; n=len(source)
    def span(sl,sc,el,ec): return Span(sl,sc,el,ec)
    def advance(text):
        nonlocal line,col
        parts=text.split("\n")
        if len(parts)==1: col += len(text)
        else: line += len(parts)-1; col = len(parts[-1])+1
    while i<n:
        ch=source[i]; sl,sc=line,col
        if ch in " \t\r":
            j=i+1
            while j<n and source[j] in " \t\r": j+=1
            advance(source[i:j]); i=j; continue
        if ch=="\n":
            out.append(Token("NEWLINE","\n",span(sl,sc,sl,sc+1))); advance("\n"); i+=1; continue
        hit=False
        for mark in profile.line_comments:
            if source.startswith(mark,i):
                j=source.find("\n",i)
                if j<0: j=n
                text=source[i:j]; out.append(Token("COMMENT",text,span(sl,sc,line,col+len(text))))
                advance(text); i=j; hit=True; break
        if hit: continue
        for a,b in profile.block_comments:
            if source.startswith(a,i):
                j=source.find(b,i+len(a)); j=n if j<0 else j+len(b)
                text=source[i:j]; advance(text); out.append(Token("COMMENT",text,span(sl,sc,line,col))); i=j; hit=True; break
        if hit: continue
        if ch in ('"',"'",'`'):
            quote=ch; j=i+1; escaped=False
            while j<n:
                c=source[j]
                if escaped: escaped=False
                elif c=='\\': escaped=True
                elif c==quote: j+=1; break
                j+=1
            text=source[i:j]; advance(text); out.append(Token("STRING",text,span(sl,sc,line,col))); i=j; continue
        if ch.isalpha() or ch=='_' or ord(ch)>127:
            j=i+1
            while j<n and (source[j].isalnum() or source[j]=='_' or ord(source[j])>127): j+=1
            text=source[i:j]; out.append(Token("IDENT",text,span(sl,sc,sl,sc+len(text)))); advance(text); i=j; continue
        if ch.isdigit():
            j=i+1
            while j<n and (source[j].isalnum() or source[j] in "._"): j+=1
            text=source[i:j]; out.append(Token("NUMBER",text,span(sl,sc,sl,sc+len(text)))); advance(text); i=j; continue
        op=next((op for op in _MULTI_OPS if source.startswith(op,i)),None)
        text=op or ch; kind="OP" if text not in "(){}[],:;." else "PUNCT"
        out.append(Token(kind,text,span(sl,sc,sl,sc+len(text)))); advance(text); i+=len(text)
    out.append(Token("EOF","",Span(line,col,line,col)))
    return out
