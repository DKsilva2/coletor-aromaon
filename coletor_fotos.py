#!/usr/bin/env python
# Robo coletor de fotos - roda no GitHub Actions (IP do GitHub, nao o do dono) -> escapa do bloqueio 429.
# Metodo: le o catalogo interno das lojas (/products.json) e o sitemap - SEM buscador, SEM chave.
# Salva candidatas em saida/<Marca>/<NOME>__N.jpg + log com fonte e data. Nao decide o que serve: so coleta.
import os, io, re, json, time, ssl, sys, urllib.request, datetime
from PIL import Image

AQUI=os.path.dirname(os.path.abspath(__file__))
ALVOS=json.load(open(os.path.join(AQUI,"alvos.json"),encoding="utf-8"))
SAIDA=os.path.join(AQUI,"saida"); os.makedirs(SAIDA,exist_ok=True)
LOG=os.path.join(AQUI,"coletor-log.jsonl")
UA=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
S=ssl.create_default_context(); S.check_hostname=False; S.verify_mode=ssl.CERT_NONE
PAUSA=float(os.environ.get("PAUSA","3.5"))
MIN_PX=int(os.environ.get("MIN_PX","800"))

LOJAS=["soghaat.co.uk","luxuryfragrances.nl","avinari.cl","perfumisimo.cl","drperfume.co.za",
       "beevora.co.uk","lattafa-usa.com","uae.afnan.com","frenchavenue.com","alwataniah.com",
       "maisonasrar.com","pariscornerperfumes.com","ardalzaafaran.com","haramainperfumes.com",
       "swissarabian.com","rasasi.com","armaf.com"]

def get(u,t=30,b=False):
    r=urllib.request.Request(u,headers={"User-Agent":UA,"Accept":"*/*","Accept-Language":"pt-BR,pt;q=0.9,en;q=0.8"})
    with urllib.request.urlopen(r,timeout=t,context=S) as x: d=x.read()
    return d if b else d.decode("utf-8","ignore")

def toks(x):
    x=re.sub(r"[^0-9A-Za-zÀ-ÿ ]"," ",x.upper())
    return set(t for t in x.split() if len(t)>2 and t not in {"ML","EDP","EDT","EAU","PARFUM","PERFUME","POUR","SET"})
def casa(a,b):
    A,B=toks(a),toks(b)
    return len(A&B)/max(len(A),len(B)) if A and B else 0.0

def salva(marca,nome,dados,url,n):
    try:
        im=Image.open(io.BytesIO(dados)); w,h=im.size
        if min(w,h)<MIN_PX: return False
        d=os.path.join(SAIDA,marca); os.makedirs(d,exist_ok=True)
        im.convert("RGB").save(os.path.join(d,f"{nome}__{n}.jpg"),quality=95)
        with open(LOG,"a",encoding="utf-8") as f:
            f.write(json.dumps({"marca":marca,"produto":nome,"arquivo":f"{nome}__{n}.jpg","url":url,
                                "px":f"{w}x{h}","loja":url.split("/")[2],
                                "data":datetime.datetime.now().astimezone().isoformat(timespec="seconds")},
                               ensure_ascii=False)+"\n")
        return True
    except Exception as e:
        print("   erro imagem:",str(e)[:70]); return False

def catalogo(d):
    try:
        j=json.loads(get(f"https://{d}/products.json?limit=250"))
        return [(p.get("title",""),p.get("images") or []) for p in j.get("products",[])]
    except Exception as e:
        print(f"   [{d}] sem catalogo json ({str(e)[:30]})"); return []

def sitemap(d):
    try:
        x=get(f"https://{d}/sitemap.xml")
        us=re.findall(r"<loc>\s*([^<\s]+)\s*</loc>",x)
        urls=[]
        for u in us[:6]:
            if u.endswith(".xml"):
                try: urls+=re.findall(r"<loc>\s*([^<\s]+)\s*</loc>",get(u))
                except Exception: pass
            else: urls.append(u)
        return urls
    except Exception: return []

def main():
    print(f"[coletor] alvos={len(ALVOS)} pausa={PAUSA}s min={MIN_PX}px",flush=True)
    cats={}
    for d in LOJAS:
        c=catalogo(d)
        if c: cats[d]=c; print(f"  [{d}] {len(c)} produtos",flush=True)
        time.sleep(PAUSA)
    for a in ALVOS:
        marca,nome=a["marca"],a["produto"]; achou=0
        for d,prods in cats.items():
            melhor,score=None,0.0
            for titulo,imgs in prods:
                s=casa(nome,titulo)
                if s>score and imgs: score,melhor=s,imgs
            if melhor and score>=0.5:
                melhor=sorted(melhor,key=lambda i:(i.get("width") or 0)*(i.get("height") or 0),reverse=True)
                for im in melhor[:6]:
                    try:
                        if salva(marca,nome,get(im.get("src",""),b=True),im.get("src",""),achou+1): achou+=1
                    except Exception: pass
                    time.sleep(PAUSA*0.5)
            if achou>=4: break
        print(f'  {"OK " if achou else "--  "}{marca[:14]:16}{nome[:30]:32}candidatas={achou}',flush=True)
    n=len(os.listdir(SAIDA)) if os.path.isdir(SAIDA) else 0
    print(f"[coletor] fim - pastas de marca na saida: {n}",flush=True)

if __name__=="__main__": main()
