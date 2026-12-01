#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Coletor v2 - roda no GitHub Actions (IP do GitHub). Varre catalogo/sitemap de MUITAS lojas.
# Regras do dono: sem pressa; se nao houver alta resolucao, aceita a menor;
# NUNCA sobrescreve o que ja existe (so acrescenta candidatas); registra fonte+data+px.
import os, io, re, json, time, ssl, urllib.request, datetime
from PIL import Image

AQUI=os.path.dirname(os.path.abspath(__file__))
ALVOS=json.load(open(os.path.join(AQUI,"alvos.json"),encoding="utf-8"))
SAIDA=os.path.join(AQUI,"saida"); os.makedirs(SAIDA,exist_ok=True)
LOG=os.path.join(AQUI,"coletor-log.jsonl")
UA=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
S=ssl.create_default_context(); S.check_hostname=False; S.verify_mode=ssl.CERT_NONE
PAUSA=float(os.environ.get("PAUSA","3.0"))
PISO=int(os.environ.get("PISO_PX","500"))      # piso aceitavel (o dono pediu: aceita menor se nao houver grande)
MIN_MATCH=float(os.environ.get("MIN_MATCH","0.8"))  # casamento apertado: quase todos os tokens do alvo
MAX_POR_PRODUTO=int(os.environ.get("MAX_POR_PRODUTO","8"))

# marcas oficiais + lojas de perfume (catalogo proprio, sem buscador)
LOJAS=["lattafa-usa.com","lattafa.com","uae.afnan.com","afnan.com","frenchavenueperfumes.com",
 "frenchavenue.com","alwataniah.com","maisonasrar.com","pariscornerperfumes.com","armaf.com",
 "ardalzaafaran.com","haramainperfumes.com","swissarabian.com","rasasi.com","ajmalperfumes.com",
 "khadlajperfumes.com","nabeelperfumes.com","widian.com","kajalperfumes.com","fragranceworld.com",
 "lattafa-perfumes.com","asgharali.com","ardalzaafaran.ae","soghaat.co.uk","luxuryfragrances.nl",
 "avinari.cl","perfumisimo.cl","drperfume.co.za","beevora.co.uk","fragranceoutlet.com",
 "perfume-price.com","notino.co.uk","douglas.nl","parfumdreams.pt","perfumesclub.pt",
 "parfemy.cz","elfaroma.com","aromatika.pl","perfumeria.pl","e-glamour.com","sweetcare.pt"]

def get(u,t=28,b=False):
    r=urllib.request.Request(u,headers={"User-Agent":UA,"Accept":"*/*","Accept-Language":"pt-BR,pt;q=0.9,en;q=0.8"})
    with urllib.request.urlopen(r,timeout=t,context=S) as x: d=x.read()
    return d if b else d.decode("utf-8","ignore")

def toks(x):
    x=re.sub(r"[^0-9A-Za-zÀ-ÿ ]"," ",x.upper())
    return set(t for t in x.split() if len(t)>2 and t not in {"ML","EDP","EDT","EAU","PARFUM","PERFUME","POUR","SET","THE","AND"})
def casa(alvo,titulo):
    A,B=toks(alvo),toks(titulo)
    if not A or not B: return 0.0
    return len(A&B)/len(A)          # fracao dos tokens do ALVO presentes no titulo (apertado)

def salva(marca,produto,dados,url,n):
    try:
        im=Image.open(io.BytesIO(dados)); w,h=im.size
        if min(w,h)<PISO: return False
        d=os.path.join(SAIDA,marca); os.makedirs(d,exist_ok=True)
        nome=f"{produto}__{n}.jpg"
        if os.path.exists(os.path.join(d,nome)): return False    # NUNCA sobrescreve
        im.convert("RGB").save(os.path.join(d,nome),quality=95)
        with open(LOG,"a",encoding="utf-8") as f:
            f.write(json.dumps({"marca":marca,"produto":produto,"arquivo":nome,"url":url,
                "px":f"{w}x{h}","loja":url.split("/")[2],
                "data":datetime.datetime.now().astimezone().isoformat(timespec="seconds")},ensure_ascii=False)+"\n")
        return True
    except Exception: return False

def catalogo(d):
    out=[]
    try:
        j=json.loads(get(f"https://{d}/products.json?limit=250"))
        for p in j.get("products",[]):
            out.append((p.get("title",""), p.get("images") or []))
        return out
    except Exception: return []

def via_sitemap(d):
    """pega URLs de produto pelo sitemap (para loja que nao e Shopify)"""
    try:
        x=get(f"https://{d}/sitemap.xml")
        us=re.findall(r"<loc>\s*([^<\s]+)\s*</loc>",x)
        for u in us[:5]:
            if u.endswith(".xml"):
                try: us+=re.findall(r"<loc>\s*([^<\s]+)\s*</loc>",get(u))
                except Exception: pass
        return [u for u in us if "/product" in u.lower() or "/produto" in u.lower()][:400]
    except Exception: return []

def og_image(u):
    try:
        x=get(u); m=re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',x)
        return m.group(1) if m else None
    except Exception: return None

def main():
    print(f"[coletor v2] alvos={len(ALVOS)} pausa={PAUSA}s piso={PISO}px casamento>={MIN_MATCH} max/prod={MAX_POR_PRODUTO}",flush=True)
    cats={}
    for d in LOJAS:
        c=catalogo(d)
        if c: cats[d]=c; print(f"  [{d}] catalogo: {len(c)} produtos",flush=True)
        time.sleep(PAUSA*0.6)
    print(f"  -> {len(cats)} lojas com catalogo",flush=True)
    total=0
    for a in ALVOS:
        marca,prod=a["marca"],a["produto"]; achou=0
        for d,prods in cats.items():
            pont=[(casa(prod,t),i) for t,i in prods if i]
            pont=[x for x in pont if x[0]>=MIN_MATCH]
            if not pont: continue
            pont.sort(reverse=True,key=lambda x:x[0])
            for sc,imgs in pont[:2]:
                imgs=sorted(imgs,key=lambda i:(i.get("width") or 0)*(i.get("height") or 0),reverse=True)
                for im in imgs[:MAX_POR_PRODUTO]:
                    try:
                        if salva(marca,prod,get(im.get("src",""),b=True),im.get("src",""),achou+1): achou+=1
                    except Exception: pass
                    time.sleep(PAUSA*0.4)
                if achou>=MAX_POR_PRODUTO: break
            if achou>=MAX_POR_PRODUTO: break
        if achou==0:
            # ultimo recurso: sitemap + og:image
            for d in LOJAS[:18]:
                us=via_sitemap(d)
                cand=[u for u in us if casa(prod,u.replace("-"," "))>=MIN_MATCH]
                for u in cand[:2]:
                    oi=og_image(u)
                    if oi:
                        try:
                            if salva(marca,prod,get(oi,b=True),oi,1): achou+=1
                        except Exception: pass
                        time.sleep(PAUSA*0.5)
                if achou: break
        total+=achou
        print(f'  {"OK " if achou else "--  "}{marca[:16]:18}{prod[:30]:32}candidatas={achou}',flush=True)
    print(f"[coletor v2] fim - total de candidatas novas: {total}",flush=True)

if __name__=="__main__": main()
