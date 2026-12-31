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
    from datetime import date
    esc=html.escape
    days=['ma','di','wo','do','vr','za','zo']; months=['jan','feb','mrt','apr','mei','jun','jul','aug','sep','okt','nov','dec']
    def label(r):
        d=date.fromisoformat(r['date']); return f'{days[d.weekday()]} {d.day} {months[d.month-1]}'
    def num(v): return f'{v:.1f}'.replace('.',',')
    names={'ecmwf_ifs025_ensemble':'ECMWF ENS','ncep_gefs025':'GFS GEFS','ncep_gefs_seamless':'GFS GEFS'}
    colors=['#dce2e9','#ffec99','#fbbf24','#c77b00']
    out=['<section id="zonpluim"><h2>Zonneschijn Randstad</h2><p>Gelijk gewicht per beschikbaar model. Modelrun onbekend. In de winter zijn de dagen korter; de kansdrempels blijven gelijk.</p>']
    out.append('<label>Termijn <select id="zontermijn" onchange="document.querySelectorAll(\'#zonpluim .zonvariant\').forEach(el=>el.hidden=el.dataset.n!==this.value)">'+''.join(f'<option value="{n}"'+(' selected' if n==15 else '')+f'>{n} dagen</option>' for n in (5,6,7,10,15))+'</select></label>')
    out.append('<p>'+ ' · '.join(f'<span style="color:{c}">■</span> {l}' for c,l in zip(colors,['Minder dan 1 uur','1 tot 3 uur','3 tot 6 uur','Minstens 6 uur']))+'</p>')
    for n in (5,6,7,10,15):
        subset=rows[:n]; out.append(f'<div class="zonvariant" data-n="{n}"'+(' hidden' if n!=15 else '')+'><h3>Zonneschijnkansen</h3>')
        for r in subset:
            p=r['prob']; d=label(r)
            if p is None: out.append(f'<p>{d}: geen gegevens</p>'); continue
            bands=[100-p[0],p[0]-p[1],p[1]-p[2],p[2]]
            bar=''.join(f'<span style="display:block;width:{v:.6f}%;background:{c};text-align:center;font-size:12px;line-height:24px;color:#222">'+(f'{v:.0f}%' if v>=12 else '')+'</span>' for v,c in zip(bands,colors))
            out.append(f'<div style="display:grid;grid-template-columns:75px 1fr;gap:6px;margin:6px 0"><small>{d}</small><div><div style="display:flex;height:24px;overflow:hidden;border-radius:4px">{bar}</div><small>≥1u {p[0]:.0f}% · ≥3u {p[1]:.0f}% · ≥6u {p[2]:.0f}%</small></div></div>')
        out.append('<h3>Verwachte zonuren en spreiding</h3>')
        # Vertical range per day, with median marker; missing values stay blank.
        ymax=max(1,math.ceil(max((r['quantiles'][2] for r in subset if r['quantiles']),default=1)))
        for r in subset:
            q=r['quantiles']; d=label(r)
            if q is None: out.append(f'<p>{d}: geen gegevens</p>');continue
            lo,mid,hi=q
            out.append(f'<div style="display:grid;grid-template-columns:75px 1fr;gap:6px;margin:7px 0"><small>{d}</small><div><div style="position:relative;height:18px;background:#f1f5f9"><span style="position:absolute;left:{lo/ymax*100:.3f}%;width:{(hi-lo)/ymax*100:.3f}%;height:18px;background:#ffe9a0"></span><span style="position:absolute;left:{mid/ymax*100:.3f}%;height:18px;border-left:3px solid #a16207"></span></div><small>{num(lo)} / <strong>{num(mid)}</strong> / {num(hi)} uur</small></div></div>')
        out.append(f'<small>Schaal 0–{ymax} uur · P20 / mediaan / P80</small><details><summary>Modelbeschikbaarheid per dag</summary>')
        for r in subset:
            sources=', '.join(esc(names.get(m['name'],m['name']))+f" ({m['members']})" for m in r['models']) or 'geen gegevens'
            out.append(f'<div><small>{label(r)}: {sources}</small></div>')
        out.append('</details></div>')
    return ''.join(out)+'</section>'
