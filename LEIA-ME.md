# Coletor de fotos - Aroma On

Coleta **candidatas** de fotos dos perfumes que faltam, rodando no **IP do GitHub**
(e nao no IP do dono) - por isso nao sofre o bloqueio 429 das lojas.

- `alvos.json`  -> os 80 produtos que faltam (30 precisam de frasco+caixa, 50 so da caixa)
- `coletor_fotos.py` -> o robo: le o catalogo interno das lojas (/products.json), sem buscador e sem chave
- `.github/workflows/coletor.yml` -> roda todo dia 09:00 UTC e tambem no botao "Run workflow"

O resultado sai como **artifact** (`fotos-candidatas`) + o log de fontes (`coletor-log.jsonl`).
Nada e publicado: sao apenas **candidatas**, para conferencia.
