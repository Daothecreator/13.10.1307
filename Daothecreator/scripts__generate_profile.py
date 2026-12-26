#!/usr/bin/env python3
"""Build a continuous, linked GitHub profile from vector type and material studies."""
from pathlib import Path
import html,json,math,hashlib,re,sys
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from effects import effects,PROFILES
ROOT=Path(__file__).resolve().parents[1]
REPOS=json.loads((ROOT/'data/repos_snapshot.json').read_text())['repositories']
def esc(x):return html.escape(str(x),quote=True)

class Type:
 def __init__(self,name,prefix):
  self.prefix=prefix;data=(ROOT/f'assets/fonts/Profile-{name}.ttf').read_bytes()
  self.tt=TTFont(ROOT/f'assets/fonts/Profile-{name}.ttf');self.gs=self.tt.getGlyphSet();self.order=self.tt.getGlyphOrder()
  self.face=hb.Face(data);self.font=hb.Font(self.face);self.upem=self.face.upem;self.font.scale=(self.upem,self.upem)
  self.paths={};self.used=set()
 def shape(self,text):
  if not text:return []
  buf=hb.Buffer();buf.add_str(text);buf.guess_segment_properties();hb.shape(self.font,buf,{'kern':True,'liga':True});return list(zip(buf.glyph_infos,buf.glyph_positions))
 def width(self,text,size):return sum(p.x_advance for i,p in self.shape(text))*size/self.upem
 def wrap(self,text,width,size):
  parts=re.findall(r'[^\s-]+-?|-+|\s+',text);lines=[];line=''
  for part in parts:
   attempt=line+part
   if self.width(attempt,size)<=width:line=attempt;continue
   if line.strip():lines.append(line.rstrip());line=''
   part=part.lstrip()
   if self.width(part,size)<=width:line=part;continue
   for c in part:
    if self.width(line+c,size)>width and line:lines.append(line);line=''
    line+=c
  if line.strip():lines.append(line.rstrip())
  return lines
 def draw(self,text,x,y,size,color):
  uses=[];cursor=0;scale=size/self.upem
  for info,pos in self.shape(text):
   gid=info.codepoint;self.used.add(gid)
   if gid not in self.paths:
    p=SVGPathPen(self.gs);self.gs[self.order[gid]].draw(p);self.paths[gid]=p.getCommands()
   xx=x+(cursor+pos.x_offset)*scale;yy=y-pos.y_offset*scale
   uses.append(f'<use href="#{self.prefix}{gid}" transform="translate({xx:.3f} {yy:.3f}) scale({scale:.7f} {-scale:.7f})"/>')
   cursor+=pos.x_advance
  return f'<g fill="{color}" data-text="{esc(text)}" data-x="{x}" data-width="{cursor*scale:.3f}" aria-hidden="true">'+''.join(uses)+'</g>'
 def defs(self):return ''.join(f'<path id="{self.prefix}{gid}" d="{self.paths[gid]}"/>' for gid in sorted(self.used))
DISPLAY=Type('Display','d');TEXT=Type('Text','t')

def mark(repo,index):
 d=repo['symbol_path'];motion=effects(index)
 return f'''<defs>
 <linearGradient id="silver" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#29343c" stop-opacity="0"/><stop offset=".32" stop-color="#7f9baa" stop-opacity=".4"/><stop offset=".58" stop-color="#edf7fc"/><stop offset=".77" stop-color="#a9c1d1" stop-opacity=".55"/><stop offset="1" stop-color="#23343f" stop-opacity="0"/></linearGradient>
 <radialGradient id="bead" cx="32%" cy="23%" r="74%"><stop stop-color="#f3faff"/><stop offset=".18" stop-color="#c8dfec"/><stop offset=".47" stop-color="#374f60"/><stop offset=".8" stop-color="#090f14"/><stop offset="1" stop-color="#aac2d0" stop-opacity=".7"/></radialGradient>
 <radialGradient id="fade"><stop offset=".48" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient>
 <linearGradient id="groove" x1="0" y1="0" x2=".8" y2="1"><stop stop-color="#a5b9c5"/><stop offset=".28" stop-color="#4e606c"/><stop offset=".52" stop-color="#18252e"/><stop offset=".82" stop-color="#6d8796"/><stop offset="1" stop-color="#13222d"/></linearGradient>
 <mask id="fieldfade"><rect width="220" height="220" fill="url(#fade)"/></mask>
 <clipPath id="cut"><path transform="translate(53 53) scale(1.14)" d="{d}"/></clipPath>
 <filter id="engrave" x="-12%" y="-12%" width="124%" height="124%" color-interpolation-filters="sRGB"><feGaussianBlur in="SourceAlpha" stdDeviation=".55" result="height"/><feSpecularLighting in="height" surfaceScale="-2.3" specularConstant=".65" specularExponent="20" lighting-color="#dcebf4" result="shine"><fePointLight x="129" y="-90" z="160"/></feSpecularLighting><feComposite in="shine" in2="SourceAlpha" operator="in" result="clipped"/><feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="clipped"/></feMerge></filter>
 <g id="phenomenon">{motion}</g>
 </defs>
 <g class="dynamic" mask="url(#fieldfade)" opacity=".82"><use href="#phenomenon"/></g>
 <g transform="translate(53 53) scale(1.14)"><path d="{d}" transform="translate(-.25 -.45)" fill="#000" stroke="#000" stroke-width="1"/><path d="{d}" fill="#17232c" stroke="url(#groove)" stroke-width=".48" filter="url(#engrave)"/></g>
 <g class="dynamic" clip-path="url(#cut)"><use href="#phenomenon"/></g>'''

def tile(repo,index,mobile=False):
 DISPLAY.used.clear();TEXT.used.clear()
 w=400 if mobile else 960;m=28 if mobile else 62
 ts=21 if mobile else 28;ds=16 if mobile else 18.5
 names=DISPLAY.wrap(repo['name'],w-m*2-(88 if mobile else 220),ts)
 desc=TEXT.wrap(repo['description'],w-m*2-(0 if mobile else 220),ds)
 step=27 if mobile else 37;body_step=24 if mobile else 29
 top=52 if mobile else 67;body_y=max(113 if mobile else 116,top+len(names)*step+16)
 h=max(230 if mobile else 258,body_y+(len(desc)-1)*body_step+(48 if mobile else 56))
 typography=''.join(DISPLAY.draw(t,m,top+i*step,ts,'#dde5ea') for i,t in enumerate(names))
 typography+=''.join(TEXT.draw(t,m,body_y+i*body_step,ds,'#98a7b1') for i,t in enumerate(desc))
 sx=268 if mobile else 732;sy=16 if mobile else max(21,(h-214)/2);ss=.5 if mobile else .94
 code=f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w*4}" height="{h*4}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(repo['name']+': '+repo['description'])}" data-effect="{PROFILES[index][1]}">
 <title>{esc(repo['name'])}</title><desc>{esc(repo['description'])}</desc>
 <defs>{DISPLAY.defs()}{TEXT.defs()}
 <radialGradient id="glass" cx="61%" cy="-18%" r="90%"><stop stop-color="#121b22" stop-opacity=".4"/><stop offset=".6" stop-color="#060b10" stop-opacity=".3"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
 <linearGradient id="edge"><stop stop-color="#324754" stop-opacity="0"/><stop offset=".37" stop-color="#90a9b9" stop-opacity=".04"/><stop offset=".61" stop-color="#deebf4" stop-opacity=".28"/><stop offset=".75" stop-color="#718b9e" stop-opacity=".06"/><stop offset="1" stop-color="#40596b" stop-opacity="0"/></linearGradient>
 <style>@media(prefers-reduced-motion:reduce){{.dynamic{{display:none}}}}</style></defs>
 <rect width="{w}" height="{h}" fill="#000"/>
 <path d="M{m*.5} 13 H{w-m*.5} V{h-12} H{m*.5}Z" fill="url(#glass)"/>
 <path d="M{m*.5} 12.5 H{w-m*.5}" fill="none" stroke="url(#edge)" stroke-width=".65"/>
 <path d="M{w-m*.5} 15 V{h-25}" fill="none" stroke="#b8d2e3" stroke-opacity=".025" stroke-width=".5"/>
 <svg x="{sx}" y="{sy:.2f}" width="{220*ss}" height="{220*ss}" viewBox="0 0 220 220" overflow="visible">{mark(repo,index)}</svg>
 {typography}
 </svg>'''
 return code

def versioned(path):
 p=ROOT/path
 return './'+path+'?v='+hashlib.sha256(p.read_bytes()).hexdigest()[:10]

def build():
 (ROOT/'assets/tiles/mobile').mkdir(parents=True,exist_ok=True)
 for i,repo in enumerate(REPOS):
  for sub,mobile in [('',False),('mobile/',True)]:
   (ROOT/f'assets/tiles/{sub}{repo["name"]}.svg').write_text(tile(repo,i,mobile)+'\n')
 profile=[]
 header=versioned('assets/field-header.webp') if (ROOT/'assets/field-header.webp').exists() else versioned('assets/field-poster.png')
 still=versioned('assets/field-poster.png')
 profile.append(f'<a href="./assets/field-poster.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="{still}"/><img src="{header}" width="100%" align="top" alt="Zero Azimuth — Ξ Θ Ϛ Σ Ψ Ϗ Ϟ"/></picture></a>')
 for repo in REPOS:
  name=repo['name'];desktop=versioned(f'assets/tiles/{name}.svg');mobile=versioned(f'assets/tiles/mobile/{name}.svg')
  profile.append(f'<a href="{repo["url"]}"><picture><source media="(max-width: 600px)" srcset="{mobile}"/><img src="{desktop}" width="100%" align="top" loading="lazy" decoding="async" alt="{esc(name+": "+repo["description"])}"/></picture></a>')
 readme='<div align="center">\n'+''.join(profile)+'\n</div>\n\n<details>\n<summary>Statement</summary>\n\n'+(ROOT/'data/original_statement.md').read_text().strip()+'\n\n</details>\n\n'
 links=[('ORCID','https://orcid.org/0009-0001-2102-3821'),('DOI','https://doi.org/10.5281/zenodo.22057113'),('zeroisthe.one','https://zeroisthe.one'),('YouTube','https://www.youtube.com/@ZeroAzimuthVivifactor'),('LinkedIn','https://www.linkedin.com/in/zeroazimuthvivifactor')]
 readme+='<p align="center">'+' &nbsp; · &nbsp; '.join(f'<a href="{u}">{n}</a>' for n,u in links)+'</p>\n'
 (ROOT/'README.md').write_text(readme)
 (ROOT/'data/motion_profiles.json').write_text(json.dumps([{'repository':r['name'],'symbol':r['symbol'],'material':PROFILES[i][0],'motion':PROFILES[i][1]} for i,r in enumerate(REPOS)],indent=2)+'\n')
 print('Built 32 unique motion profiles, 64 vector tiles, continuous native README.')
if __name__=='__main__':build()

