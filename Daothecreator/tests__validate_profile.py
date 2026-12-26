"""Validate public content, links, vector assets, and the encoded motion deliverable."""
from pathlib import Path
from html.parser import HTMLParser
import json,re,struct,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
repos=json.loads((ROOT/'data/repos_snapshot.json').read_text())['repositories']
assert len(repos)==len({r['name'] for r in repos})==32
assert len({r['symbol'] for r in repos})==32
readme=(ROOT/'README.md').read_text()
assert (ROOT/'data/original_statement.md').read_text().strip() in readme
assert not re.search(r'[\u0400-\u04ff]',readme)
assert not re.search(r'<(?:script|iframe|style)\b',readme,re.I)
class Images(HTMLParser):
 def __init__(self):super().__init__();self.images=[];self.sources=[];self.links=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='img':self.images.append(a)
  if tag=='source':self.sources.append(a)
  if tag=='a':self.links.append(a.get('href',''))
parser=Images();parser.feed(readme)
assert len(parser.images)==33
assert all(x.get('align')=='top' and x.get('width')=='100%' for x in parser.images)
assert 'mercury-profile' not in readme
for source in [x['src'] for x in parser.images]+[x['srcset'] for x in parser.sources]:
 assert (ROOT/source.split('?')[0]).is_file(),source
ns={'s':'http://www.w3.org/2000/svg'};kinds=[]
for i,r in enumerate(repos):
 assert r['url']==f'https://github.com/Daothecreator/{r["name"]}' and r['url'] in parser.links
 assert r['description'] and r['description_source'].startswith('https://github.com/Daothecreator/')
 for sub in ['', 'mobile/']:
  file=ROOT/f'assets/tiles/{sub}{r["name"]}.svg';text=file.read_text();svg=ET.fromstring(text)
  assert svg.find('s:title',ns).text==r['name']
  assert svg.find('s:desc',ns).text==r['description']
  assert r['symbol_path'] in text
  assert svg.findall('.//s:animate',ns),f'No native motion: {file}'
  assert not svg.findall('.//s:image',ns),'Repository fields must remain native vectors.'
  assert not svg.findall('.//s:script',ns) and not svg.findall('.//s:foreignObject',ns)
  assert not re.search(r'(?:href|src)="(?:https?://|data:)',text)
  assert 'prefers-reduced-motion' in text
  ids={e.attrib['id'] for e in svg.iter() if 'id' in e.attrib}
  for e in svg.iter():
   href=e.attrib.get('href','')
   if href.startswith('#'):assert href[1:] in ids,href
   assert href not in ['#d0','#t0'],'Missing font glyph'
  w=float(svg.attrib['viewBox'].split()[2]);outlined=[e for e in svg.iter() if 'data-text' in e.attrib]
  assert outlined,'Exact vector lettering is missing.'
  for e in outlined:assert float(e.attrib['data-x'])+float(e.attrib['data-width'])<w-20,e.attrib['data-text']
  actual=''.join(e.attrib['data-text'] for e in outlined)
  expected=r['name']+r['description']
  assert re.sub(r'\s','',actual)==re.sub(r'\s','',expected),f'Altered or truncated text: {r["name"]}'
  if not sub:kinds.append(svg.attrib['data-effect'])
assert len(set(kinds))==32
motion=json.loads((ROOT/'data/motion_profiles.json').read_text())
assert [m['motion'] for m in motion]==kinds
poster=(ROOT/'assets/field-poster.png').read_bytes()
assert poster[:8]==b'\x89PNG\r\n\x1a\n'
w,h=struct.unpack('>II',poster[16:24]);assert (w,h)==(3840,1600),(w,h)
webp=(ROOT/'assets/field-header.webp').read_bytes()
assert webp[:4]==b'RIFF' and webp[8:12]==b'WEBP'
offset=12;frames=0;duration=0;dimensions=None;loop=None
while offset+8<=len(webp):
 name=webp[offset:offset+4];size=int.from_bytes(webp[offset+4:offset+8],'little');payload=webp[offset+8:offset+8+size]
 if name==b'VP8X':dimensions=(1+int.from_bytes(payload[4:7],'little'),1+int.from_bytes(payload[7:10],'little'))
 if name==b'ANIM':loop=int.from_bytes(payload[4:6],'little')
 if name==b'ANMF':frames+=1;duration+=int.from_bytes(payload[12:15],'little')
 offset+=8+size+(size%2)
assert frames>=240,frames
assert 11900<=duration<=12100,duration
assert dimensions==(1920,800),dimensions
assert loop==0,'Animation must loop continuously.'
assert len(webp)<20*1024*1024,'Animation exceeds the delivery budget.'
print(f'PASS: 32 linked repositories, 32 distinct animated marks, 64 vector layouts, full English content, 4K poster, {frames} animation frames.')

