#!/usr/bin/env python3
"""Gera o painel ao vivo do perfil (roda no GitHub Actions, só biblioteca padrão).

  python3 painel.py org      --svg profile/assets/painel.svg --readme profile/README.md
  python3 painel.py pessoal  --svg profile/painel.svg        --readme README.md --usuario objetivatech

org:     notas do PageSpeed Insights de ranktop.com.br + últimos posts do blog
pessoal: números públicos do GitHub + últimos posts do blog

Também reescreve o trecho entre <!-- BLOG:INICIO --> e <!-- BLOG:FIM --> do
README com links clicáveis (links dentro de SVG não funcionam no GitHub).
Se uma fonte de dados falhar, reaproveita o último valor salvo no .json ao lado do SVG.
"""
import argparse
import datetime as dt
import html
import json
import os
import pathlib
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

SITE = "https://ranktop.com.br"
FEED = "https://ranktop.com.br/api/feed.xml"
NAVY, CLARO, CINZA, GELO, FUNDO = "#073169", "#98B6DD", "#737373", "#EDECED", "#04193A"
FONTE = "Arimo, 'Helvetica Neue', Arial, Helvetica, sans-serif"
UTM = "utm_source=github&utm_medium=perfil&utm_campaign={}"


def get(url, headers=None, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "perfil-github-painel/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def posts(n):
    raiz = ET.fromstring(get(FEED))
    itens = []
    for it in raiz.iter("item"):
        data = it.findtext("pubDate") or ""
        try:
            data = dt.datetime.strptime(data[:16], "%a, %d %b %Y").strftime("%d/%m/%Y")
        except ValueError:
            data = ""
        itens.append({"titulo": (it.findtext("title") or "").strip(), "link": (it.findtext("link") or "").strip(), "data": data})
        if len(itens) == n:
            break
    return itens


def pagespeed():
    cats = ["performance", "accessibility", "best-practices", "seo"]
    q = [("url", SITE), ("strategy", "mobile")] + [("category", c) for c in cats]
    if os.environ.get("PSI_API_KEY"):
        q.append(("key", os.environ["PSI_API_KEY"]))
    d = json.loads(get("https://www.googleapis.com/pagespeedonline/v5/runPagespeed?" + urllib.parse.urlencode(q), timeout=180))
    c = d["lighthouseResult"]["categories"]
    return {k: round(c[k]["score"] * 100) for k in cats}


def github(usuario):
    h = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    u = json.loads(get(f"https://api.github.com/users/{usuario}", h))
    repos = json.loads(get(f"https://api.github.com/users/{usuario}/repos?per_page=100&type=owner", h))
    langs = {}
    for r in repos:
        if r.get("fork") or not r.get("language"):
            continue
        langs[r["language"]] = langs.get(r["language"], 0) + max(r.get("size", 1), 1)
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda x: -x[1])[:5]
    return {
        "repos": u.get("public_repos", 0),
        "seguidores": u.get("followers", 0),
        "estrelas": sum(r.get("stargazers_count", 0) for r in repos),
        "desde": (u.get("created_at") or "")[:4],
        "linguagens": [(k, round(v * 100 / total)) for k, v in top],
    }


def corta(t, n):
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def e(t):
    return html.escape(str(t), quote=True)


def moldura(w, h, corpo, titulo):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">
<title>{e(titulo)}</title>
<defs>
  <pattern id="pts" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.1" fill="{CLARO}" fill-opacity=".13"/></pattern>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{FUNDO}"/><stop offset="1" stop-color="{NAVY}"/></linearGradient>
</defs>
<rect width="{w}" height="{h}" rx="16" fill="url(#bg)"/><rect width="{w}" height="{h}" rx="16" fill="url(#pts)"/>
<rect x=".75" y=".75" width="{w-1.5}" height="{h-1.5}" rx="16" fill="none" stroke="{CLARO}" stroke-opacity=".28" stroke-width="1.5"/>
{corpo}
</svg>
"""


def lista_posts(itens, x, y, larg_chars):
    out = [f'<text x="{x}" y="{y}" font-family="{FONTE}" font-size="13" font-weight="700" letter-spacing="3" fill="{CLARO}">ÚLTIMOS NO BLOG</text>']
    for i, p in enumerate(itens):
        yy = y + 36 + i * 50
        out.append(f'<g>'
                   f'<polygon points="{x},{yy} {x+8},{yy-10} {x+16},{yy}" fill="{CLARO}"/>'
                   f'<text x="{x+26}" y="{yy}" font-family="{FONTE}" font-size="15.5" font-weight="700" fill="#fff">{e(corta(p["titulo"], larg_chars))}</text>'
                   f'<text x="{x+26}" y="{yy+19}" font-family="{FONTE}" font-size="12.5" fill="{GELO}" fill-opacity=".75">{e(p["data"])} · ranktop.com.br/blog</text></g>')
    return "".join(out)


def anel(cx, cy, nota, rotulo, i):
    r, circ = 38, 2 * 3.14159 * 38
    if not isinstance(nota, int):
        cor = CINZA
    else:
        cor = "#7ee2a8" if nota >= 90 else ("#f5c26b" if nota >= 50 else "#f28b82")
    alvo = circ * (1 - nota / 100) if isinstance(nota, int) else circ
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#fff" stroke-opacity=".1" stroke-width="8"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{cor}" stroke-width="8" stroke-linecap="round" '
            f'stroke-dasharray="{circ:.1f}" stroke-dashoffset="{circ:.1f}" transform="rotate(-90 {cx} {cy})">'
            f'<animate attributeName="stroke-dashoffset" from="{circ:.1f}" to="{alvo:.1f}" begin="{.2+i*.15}s" dur="1.2s" fill="freeze" calcMode="spline" keyTimes="0;1" keySplines=".2 .7 .2 1"/></circle>'
            f'<text x="{cx}" y="{cy+9}" text-anchor="middle" font-family="{FONTE}" font-size="26" font-weight="900" fill="#fff">{e(nota)}</text>'
            f'<text x="{cx}" y="{cy+66}" text-anchor="middle" font-family="{FONTE}" font-size="13" fill="{GELO}">{e(rotulo)}</text>')


def svg_org(dados):
    ps, itens = dados.get("pagespeed") or {}, dados.get("posts") or []
    rot = [("performance", "Desempenho"), ("accessibility", "Acessibilidade"), ("best-practices", "Boas práticas"), ("seo", "SEO")]
    aneis = "".join(anel(80 + (i % 2) * 130, 105 + (i // 2) * 130, ps.get(k, "—"), r, i) for i, (k, r) in enumerate(rot))
    corpo = f"""<text x="36" y="44" font-family="{FONTE}" font-size="13" font-weight="700" letter-spacing="3" fill="{CLARO}">RANKTOP.COM.BR · MOBILE</text>
{aneis}
<line x1="330" y1="30" x2="330" y2="330" stroke="{CLARO}" stroke-opacity=".25"/>
{lista_posts(itens, 360, 44, 55)}
<text x="864" y="344" text-anchor="end" font-family="{FONTE}" font-size="11.5" fill="{GELO}" fill-opacity=".6">Atualizado em {e(dados['atualizado'])} · Lighthouse via PageSpeed Insights</text>"""
    return moldura(900, 360, corpo, "Painel ao vivo: notas do PageSpeed Insights de ranktop.com.br e últimos posts do blog")


def svg_pessoal(dados):
    g, itens = dados.get("github") or {}, dados.get("posts") or []
    nums = [("Repositórios", g.get("repos", "—")), ("Estrelas", g.get("estrelas", "—")), ("Seguidores", g.get("seguidores", "—")), ("No GitHub desde", g.get("desde", "—"))]
    blocos = "".join(
        f'<rect x="{36+(i%2)*140}" y="{62+(i//2)*86}" width="128" height="74" rx="12" fill="{CLARO}" fill-opacity=".12" stroke="{CLARO}" stroke-opacity=".35"/>'
        f'<text x="{52+(i%2)*140}" y="{100+(i//2)*86}" font-family="{FONTE}" font-size="26" font-weight="900" font-style="italic" fill="#fff">{e(v)}</text>'
        f'<text x="{52+(i%2)*140}" y="{122+(i//2)*86}" font-family="{FONTE}" font-size="12" fill="{GELO}">{e(k)}</text>'
        for i, (k, v) in enumerate(nums))
    langs, x = [], 36
    for nome, pct in (g.get("linguagens") or [])[:4]:
        langs.append(f'<text x="36" y="{258+len(langs)*20}" font-family="{FONTE}" font-size="13" fill="{GELO}">{e(nome)}</text>'
                     f'<rect x="130" y="{249+len(langs)*20}" width="140" height="8" rx="4" fill="#fff" fill-opacity=".1"/>'
                     f'<rect x="130" y="{249+len(langs)*20}" width="{max(4, 140*pct/100):.0f}" height="8" rx="4" fill="{CLARO}"/>'
                     f'<text x="284" y="{258+len(langs)*20}" text-anchor="end" font-family="{FONTE}" font-size="12" fill="{CLARO}">{pct}%</text>')
    corpo = f"""<text x="36" y="44" font-family="{FONTE}" font-size="13" font-weight="700" letter-spacing="3" fill="{CLARO}">GITHUB · PÚBLICO</text>
{blocos}
<text x="36" y="236" font-family="{FONTE}" font-size="12" font-weight="700" letter-spacing="2" fill="{CLARO}">LINGUAGENS</text>
{''.join(langs)}
<line x1="330" y1="30" x2="330" y2="330" stroke="{CLARO}" stroke-opacity=".25"/>
{lista_posts(itens, 360, 44, 55)}
<text x="864" y="344" text-anchor="end" font-family="{FONTE}" font-size="11.5" fill="{GELO}" fill-opacity=".6">Atualizado em {e(dados['atualizado'])}</text>"""
    return moldura(900, 360, corpo, "Atividade: números públicos do GitHub e últimos posts do blog da RankTop")


def atualiza_readme(caminho, itens, campanha):
    if not caminho or not pathlib.Path(caminho).exists():
        return
    md = "\n".join(f"- [{p['titulo']}]({p['link']}?{UTM.format(campanha)})" for p in itens)
    txt = pathlib.Path(caminho).read_text(encoding="utf-8")
    novo = re.sub(r"(<!-- BLOG:INICIO -->)(.*?)(<!-- BLOG:FIM -->)", lambda m: f"{m.group(1)}\n{md}\n{m.group(3)}", txt, flags=re.S)
    pathlib.Path(caminho).write_text(novo, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modo", choices=["org", "pessoal"])
    ap.add_argument("--svg", required=True)
    ap.add_argument("--readme")
    ap.add_argument("--usuario", default="objetivatech")
    a = ap.parse_args()

    cache = pathlib.Path(a.svg).with_suffix(".json")
    dados = json.loads(cache.read_text()) if cache.exists() else {}
    try:
        dados["posts"] = posts(4)
    except Exception as ex:  # mantém o último valor salvo
        print("blog falhou:", ex)
    if a.modo == "org":
        try:
            dados["pagespeed"] = pagespeed()
        except Exception as ex:
            print("pagespeed falhou:", ex)
    else:
        try:
            dados["github"] = github(a.usuario)
        except Exception as ex:
            print("github falhou:", ex)
    dados["atualizado"] = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).strftime("%d/%m/%Y")

    pathlib.Path(a.svg).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.svg).write_text(svg_org(dados) if a.modo == "org" else svg_pessoal(dados), encoding="utf-8")
    cache.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    atualiza_readme(a.readme, dados.get("posts") or [], "perfil-org" if a.modo == "org" else "perfil-diogo")
    print(json.dumps(dados, ensure_ascii=False)[:600])


if __name__ == "__main__":
    main()
