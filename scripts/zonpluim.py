"""Equal model weighting; missing days are not zero sunshine."""
import json, math, sys
from pathlib import Path

def summarize(models):
    dates=sorted({d for m in models for d in m['days']})
    result=[]
    for d in dates:
        groups=[]
        for m in models:
            vals=[v for v in m['days'].get(d,[]) if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and 0<=v<=25]
            if len(vals)>=5: groups.append((m['model'],vals))
        if not groups:
            result.append(dict(date=d,models=[],prob=None,quantiles=None));continue
        weighted=sorted((v,1/(len(groups)*len(a))) for _,a in groups for v in a)
        def q(p):
            c=0
            for v,w in weighted:
                c+=w
                if c+1e-12>=p:return v
            return weighted[-1][0]
        probs=[100*sum(sum(v>=t for v in a)/len(a) for _,a in groups)/len(groups) for t in (1,3,6)]
        result.append(dict(date=d,models=[dict(name=n,members=len(a)) for n,a in groups],prob=probs,quantiles=[q(p) for p in (.2,.5,.8)]))
    return result

def render(rows):
    import html
    out=['<section id="zonpluim"><h2>Zonneschijn Randstad</h2><p>Kansen op minstens 1, 3 en 6 uur. Gelijk gewicht per beschikbare modelbron; P20/P50/P80 uit gewogen leden. Modelrun onbekend.</p>']
    out.append('<label>Termijn <select id="zontermijn" onchange="document.querySelectorAll(\'#zonpluim .zondag\').forEach((el,i)=>el.hidden=i>=Number(this.value))">'+''.join(f'<option value="{n}"'+(' selected' if n==10 else '')+f'>{n} dagen</option>' for n in (5,6,7,10,15))+'</select></label><p>Grijs: minder dan 1 uur; geel: 1–3 uur; goud: 3–6 uur; oranje: minstens 6 uur.</p>')
    for i,r in enumerate(rows):
        attr='class="zondag"'+(' hidden' if i>=10 else '')
        d=html.escape(r['date']);p=r['prob'];q=r['quantiles']
        month=int(d[5:7]) if len(d)==10 and d[5:7].isdigit() else 0
        season='Winter: korte dagen' if month in (12,1,2) else 'Zomer: lange dagen' if month in (6,7,8) else 'Voorjaar' if month in (3,4,5) else 'Najaar' if month in (9,10,11) else ''
        if p is None:out.append(f'<p {attr}>{d}: geen volledige zongegevens.</p>');continue
        bands=[100-p[0],p[0]-p[1],p[1]-p[2],p[2]]
        bar=''.join(f'<span style="display:inline-block;width:{v:.6f}%;height:18px;background:{c}"></span>' for v,c in zip(bands,['#e2e8f0','#ffe9a0','#f6bd42','#c67a13']))
        sources=', '.join(html.escape(m['name'])+' ('+str(m['members'])+')' for m in r['models'])
        out.append(f'<p {attr}><strong>{d}</strong> <small>{season}</small><br>{bar}<br>≥1 uur: {p[0]:.0f}% · ≥3 uur: {p[1]:.0f}% · ≥6 uur: {p[2]:.0f}%<br>Zonuren P20 / P50 / P80: {q[0]:.1f} / {q[1]:.1f} / {q[2]:.1f}<br><small>{sources}</small></p>')
    return ''.join(out)+'</section>'
