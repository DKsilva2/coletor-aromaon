#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Coletor v3 - roda no GitHub Actions (IP do GitHub). Varre catalogo/sitemap de MUITAS lojas.
#
# Regras do dono (mantidas da v2):
#   - sem pressa; se nao houver alta resolucao, aceita a menor;
#   - NUNCA sobrescreve o que ja existe (so acrescenta candidatas);
#   - registra fonte + data + px em coletor-log.jsonl.
#
# NOVIDADE v3 (o que faltava): ETAPA DE BUSCA em buscador (DuckDuckGo HTML + Bing)
#   para os alvos que as lojas NAO acharam. Filtra resultados que parecam pagina
#   de produto, abre a pagina, pega og:image e baixa se >= PISO px.
#   - User-Agent de navegador; pausa de 3-6s entre buscas;
#   - no maximo ~40 buscas por rodada (MAX_BUSCAS);
#   - RETOMADA por historico: se o alvo ja tem log, pula.
#   - ACRESCENTA dominios novos de marcas/perfumarias conhecidas.
import os, io, re, json, time, ssl, html, random, urllib.parse, urllib.request, datetime
from PIL import Image

AQUI=os.path.dirname(os.path.abspath(__file__))
ALVOS=json.load(open(os.path.join(AQUI,"alvos.json"),encoding="utf-8"))
SAIDA=os.path.join(AQUI,"saida"); os.makedirs(SAIDA,exist_ok=True)
LOG=os.path.join(AQUI,"coletor-log.jsonl")
UA=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
S=ssl.create_default_context(); S.check_hostname=False; S.verify_mode=ssl.CERT_NONE
PAUSA=float(os.environ.get("PAUSA","3.0"))
PISO=int(os.environ.get("PISO_PX") or os.environ.get("MIN_PX") or "500")  # piso aceitavel
MIN_MATCH=float(os.environ.get("MIN_MATCH","0.8"))   # casamento apertado: quase todos os tokens do alvo
MAX_POR_PRODUTO=int(os.environ.get("MAX_POR_PRODUTO","8"))
MAX_BUSCAS=int(os.environ.get("MAX_BUSCAS","40"))    # teto de buscas por rodada (retomavel)
PAUSA_BUSCA_MIN=float(os.environ.get("PAUSA_BUSCA_MIN","3.0"))
PAUSA_BUSCA_MAX=float(os.environ.get("PAUSA_BUSCA_MAX","6.0"))

# marcas oficiais + lojas de perfume (catalogo proprio, sem buscador)
LOJAS=["lattafa-usa.com","lattafa.com","uae.afnan.com","afnan.com","frenchavenueperfumes.com",
 "frenchavenue.com","alwataniah.com","maisonasrar.com","pariscornerperfumes.com","armaf.com",
 "ardalzaafaran.com","haramainperfumes.com","swissarabian.com","rasasi.com","ajmalperfumes.com",
 "khadlajperfumes.com","nabeelperfumes.com","widian.com","kajalperfumes.com","fragranceworld.com",
 "lattafa-perfumes.com","asgharali.com","ardalzaafaran.ae","soghaat.co.uk","luxuryfragrances.nl",
 "avinari.cl","perfumisimo.cl","drperfume.co.za","beevora.co.uk","fragranceoutlet.com",
 "perfume-price.com","notino.co.uk","douglas.nl","parfumdreams.pt","perfumesclub.pt",
 "parfemy.cz","elfaroma.com","aromatika.pl","perfumeria.pl","e-glamour.com","sweetcare.pt",
 # --- v3: dominios acrescentados (marcas e perfumarias) ---
 "maisonalhambra.com","maisonalhambra.ae","maison-alhambra.com","alwataniah.ae","armaf.ae",
 "pariscorner.com","pariscorner.fr","notino.com","notino.pt","notino.es","douglas.com",
 "douglas.es","parfumdreams.com","parfumdreams.nl","parfumdreams.co.uk","parfumdreams.se",
 "nasoaparfums.com","ausliebezumduft.de","fragrancex.com","fragrancenet.com","perfumania.com",
 "perfume.com","maxaroma.com","lucky-scent.com","beautinow.com","theperfumeshop.com",
 "thebay.com","marionnaud.pt","marionnaud.fr","lagunaperfumes.com","perfumesdemeire.com",
 "perfumariasenior.com","gotbeautyshop.com","sesnineshopping.com","zafraan.com","kesarperfumes.com",
 "gulfperfume.com","evasparfume.com","alharamainperfumes.com","albait.com","newenglishperfume.com"]

# dominios que NUNCA sao pagina de produto (para as buscas)
BLOCK=["youtube.com","youtu.be","facebook.com","fb.com","instagram.com","pinterest.","twitter.com",
 "x.com","wikipedia.","reddit.com","amazon.","ebay.","google.","duckduckgo.com","bing.com",
 "tiktok.com","linkedin.com","whatsapp.com","wa.me","blogspot","medium.com","quora.com",
 "fragrantica.com","basenotes.net","parfumo.","tripadvisor"]

def get(u,t=28,b=False):
    r=urllib.request.Request(u,headers={"User-Agent":UA,"Accept":"*/*",
        "Accept-Language":"pt-BR,pt;q=0.9,en;q=0.8"})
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
        x=get(u)
        m=(re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',x)
           or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',x)
           or re.search(r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',x))
        if not m: return None
        img=m.group(1).strip()
        if img.startswith("//"): img="https:"+img
        elif img.startswith("/"): img=u.split("/")[0]+"//"+u.split("/")[2]+img
        return img
    except Exception: return None

# ---------------- ETAPA DE BUSCA (v3) ----------------
def ha_log():
    """conjunto de (marca,produto) ja registrados -> retomada por historico"""
    st=set()
    if os.path.exists(LOG):
        try:
            for ln in open(LOG,encoding="utf-8"):
                ln=ln.strip()
                if not ln: continue
                try:
                    j=json.loads(ln); st.add((j.get("marca"),j.get("produto")))
                except Exception: pass
        except Exception: pass
    return st

def parece_produto(url):
    u=url.lower()
    d=urllib.parse.urlparse(u).netloc
    if any(b in d for b in BLOCK): return False
    if any(b in u for b in BLOCK): return False
    pistas=("/product","/produto","/perfume","/parfum","/fragancia","/item","/p/","/shop/",
            "/buy","/loja","/catalogo","/collections/","/fragrance","/eau-de","/edp")
    if any(p in u for p in pistas): return True
    if any(k in d for k in ("perfum","parfum","fragran","aroma","scent","oud","attar")): return True
    return False

def ddg_links(q):
    """resultados do DuckDuckGo (HTML endpoint)"""
    out=[]
    try:
        x=get("https://html.duckduckgo.com/html/?q="+urllib.parse.quote(q))
        for href in re.findall(r'class="result__a"[^>]*href="([^"]+)"',x):
            if "uddg=" in href:
                try:
                    u=urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg",[href])[0]
                except Exception: u=href
            else:
                u=href
            u=html.unescape(urllib.parse.unquote(u))
            if u.startswith("http"): out.append(u)
    except Exception: pass
    return out

def bing_links(q):
    """resultados do Bing (HTML)"""
    out=[]
    try:
        x=get("https://www.bing.com/search?q="+urllib.parse.quote(q))
        for href in re.findall(r'<h2>\s*<a[^>]+href="(https?://[^"]+)"',x):
            out.append(html.unescape(href))
    except Exception: pass
    return out

def resolve_final(u):
    """segue redirecionadores de buscador (bing.com/ck, duckduckgo.com/l) ate a URL real"""
    try:
        r=urllib.request.Request(u,headers={"User-Agent":UA})
        with urllib.request.urlopen(r,timeout=20,context=S) as x:
            return x.geturl()
    except Exception:
        return u

def busca_imagem(a,orcamento):
    """busca em buscador; devolve (achou, usadas). Consome ate 2 buscas (DDG+Bing)."""
    marca, prod = a["marca"], a["produto"]
    termo = f'"{marca.replace(chr(45)," ")}" {prod}'.strip()
    achou=0; usadas=0; vistos=set()
    for engine in (ddg_links, bing_links):
        if usadas>=2 or orcamento-usadas<1: break
        if achou>=3: break
        try: links=engine(termo)
        except Exception: links=[]
        usadas+=1
        if orcamento-usadas<0: break
        # candidatos: pagina de produto + tokens do produto no titulo/url
        cand=[]
        for u in links:
            if u in vistos: continue
            vistos.add(u)
            if "ad_domain=" in u: continue                       # anuncio do DDG
            if any(r in u for r in ("bing.com/ck","duckduckgo.com/l","www.google.com/url")):  # redirecionador
                u=resolve_final(u)
            alvo_url=u.replace("-"," ").replace("/"," ")
            if parece_produto(u) or casa(prod,alvo_url)>=0.5:
                cand.append(u)
        for u in cand[:5]:
            oi=og_image(u)
            if not oi: continue
            try:
                if salva(marca,prod,get(oi,b=True),oi,achou+1):
                    achou+=1
                    print(f"    [busca] {prod[:26]:28} <- {oi[:80]}",flush=True)
                    if achou>=3: break
            except Exception: pass
            time.sleep(random.uniform(PAUSA_BUSCA_MIN,PAUSA_BUSCA_MAX)*0.4)
        if usadas>=2: break
    return achou, usadas

def main():
    print(f"[coletor v3] alvos={len(ALVOS)} pausa={PAUSA}s piso={PISO}px casamento>={MIN_MATCH} "
          f"max/prod={MAX_POR_PRODUTO} max_buscas={MAX_BUSCAS}",flush=True)
    ja=ha_log()
    print(f"  [retomada] {len(ja)} pares (marca,produto) ja no log -> serao pulados",flush=True)

    cats={}
    for d in LOJAS:
        c=catalogo(d)
        if c: cats[d]=c; print(f"  [{d}] catalogo: {len(c)} produtos",flush=True)
        time.sleep(PAUSA*0.6)
    print(f"  -> {len(cats)} lojas com catalogo",flush=True)

    total=0; total_busca=0; buscas=0
    for a in ALVOS:
        marca,prod=a["marca"],a["produto"]
        if (marca,prod) in ja:
            print(f'  == {marca[:16]:18}{prod[:32]:34}ja no log (retomada) - pulado',flush=True)
            continue
        achou=0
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
            # fallback sitemap + og:image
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
        if achou==0 and buscas<MAX_BUSCAS:
            # NOVIDADE v3: busca em buscador
            a_achou,usadas=busca_imagem(a,MAX_BUSCAS-buscas)
            buscas+=usadas; achou+=a_achou; total_busca+=a_achou
            if usadas and buscas<MAX_BUSCAS: time.sleep(random.uniform(PAUSA_BUSCA_MIN,PAUSA_BUSCA_MAX))
        elif achou==0:
            print("    (teto de buscas da rodada atingido - retoma na proxima)",flush=True)
        total+=achou
        print(f'  {"OK " if achou else "--  "}{marca[:16]:18}{prod[:32]:34}candidatas={achou}',flush=True)
    print(f"[coletor v3] fim - candidatas novas: {total} (via busca: {total_busca}); "
          f"buscas usadas: {buscas}/{MAX_BUSCAS}",flush=True)

if __name__=="__main__": main()
